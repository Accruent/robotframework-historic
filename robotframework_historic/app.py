from flask import Flask, render_template, request, redirect, url_for, session
from flask_mysqldb import MySQL, MySQLdb
import bcrypt
import secrets
import string
import pytz
import datetime
import logging
import platform
import time
from . import system_info
from .args import parse_options

app = Flask(__name__, template_folder="templates")
app.logger.setLevel(logging.INFO)
mysql = MySQL()
CENTRAL = pytz.timezone("US/Central")


@app.route("/", methods=["GET"])
def index():
    cursor = mysql.connection.cursor()
    use_db(cursor, "robothistoric")
    cursor.execute("select * from TB_PROJECT ORDER BY Project_Name ASC;")
    data = cursor.fetchall()
    data = convert_utc_to_cst(data)
    version = system_info.safe(_mysql_version)
    status = system_info.mysql_support_status(
        None if version == system_info.UNKNOWN else version, datetime.date.today()
    )
    footer = {"build": _central_build_info(), "maintenance_due": status != "ok"}
    return render_template("index.html", data=data, footer=footer)


def _central_build_info():
    build = system_info.build_info()
    build["build_date"] = system_info.to_central(build["build_date"])
    build["started"] = system_info.to_central(build["started"])
    return build


def _mysql_version():
    cursor = mysql.connection.cursor()
    cursor.execute("SELECT VERSION()")
    return cursor.fetchone()[0]


def _last_result():
    cursor = mysql.connection.cursor()
    cursor.execute("SELECT MAX(Last_Updated) FROM robothistoric.TB_PROJECT")
    return cursor.fetchone()[0]


def _project_count():
    cursor = mysql.connection.cursor()
    cursor.execute("SELECT COUNT(*) FROM robothistoric.TB_PROJECT")
    return cursor.fetchone()[0]


def _schema_sizes():
    cursor = mysql.connection.cursor()
    cursor.execute(
        "SELECT TABLE_SCHEMA, SUM(DATA_LENGTH + INDEX_LENGTH) "
        "FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = 'robothistoric' "
        "OR TABLE_SCHEMA IN (SELECT Project_Name FROM robothistoric.TB_PROJECT) "
        "GROUP BY TABLE_SCHEMA ORDER BY 2 DESC"
    )
    return [(name, int(size or 0)) for name, size in cursor.fetchall()]


def _mb(size):
    return round(size / (1024 * 1024), 1)


@app.route("/system", methods=["GET"])
def system():
    if session.get("role") != "lead":
        return "Forbidden", 403
    version = system_info.safe(_mysql_version)
    known = None if version == system_info.UNKNOWN else version
    last_result = system_info.safe(_last_result)
    if last_result not in (None, system_info.UNKNOWN):
        last_result = system_info.to_central(last_result)
    sizes = system_info.safe(_schema_sizes)
    if sizes == system_info.UNKNOWN:
        total_size_mb = top_projects = system_info.UNKNOWN
    else:
        total_size_mb = _mb(sum(size for _, size in sizes))
        top_projects = [
            (name, _mb(size)) for name, size in sizes if name != "robothistoric"
        ][:5]
    return render_template(
        "system.html",
        build=_central_build_info(),
        mysql_version=version,
        mysql_status=system_info.mysql_support_status(known, datetime.date.today()),
        mysql_support_end=system_info.support_end(known),
        last_result=last_result,
        project_count=system_info.safe(_project_count),
        total_size_mb=total_size_mb,
        top_projects=top_projects,
        python_version=platform.python_version(),
        flask_version=system_info.package_version("Flask"),
        flask_mysqldb_version=system_info.package_version("flask-mysqldb"),
    )


@app.route("/redirect")
def redirect_url():
    return render_template("redirect.html")


@app.route("/<db>/deldbconf", methods=["GET"])
def delete_db_conf(db):
    if session.get("role") != "lead":
        return "Forbidden", 403
    return render_template("deldbconf.html", db_name=db)


@app.route("/<db>/delete", methods=["GET"])
def delete_db(db):
    if session.get("role") != "lead":
        return "Forbidden", 403
    cursor = mysql.connection.cursor()
    cursor.execute("DROP DATABASE %s;" % db)  # noqa: UP031 -- SQL identifier; query text unchanged
    # use_db(cursor, "robothistoric")
    cursor.execute("DELETE FROM robothistoric.TB_PROJECT WHERE Project_Name='%s';" % db)  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
    mysql.connection.commit()
    return redirect(url_for("index"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"].encode("utf-8")

        curl = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        use_db(curl, "accounts")
        curl.execute("SELECT * FROM TB_USERS WHERE email=%s", (email,))
        user = curl.fetchone()
        curl.close()

        if len(user) > 0:
            if bcrypt.hashpw(password, user["password"].encode("utf-8")) == user[
                "password"
            ].encode("utf-8"):
                session["name"] = user["name"]
                session["email"] = user["email"]
                session["role"] = user["role"]
                return redirect(url_for("index"))
            else:
                return redirect("/login")
        else:
            return redirect("/login")
    else:
        return render_template("login.html")


@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("role") != "lead":
        return "Forbidden", 403
    if request.method == "GET":
        return render_template("register.html")
    else:
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"].encode("utf-8")
        role = request.form.get("role", "viewer")
        hash_password = bcrypt.hashpw(password, bcrypt.gensalt())

        cur = mysql.connection.cursor()
        use_db(cur, "accounts")
        cur.execute(
            "INSERT INTO TB_USERS (name, email, password, role) VALUES (%s,%s,%s,%s)",
            (
                name,
                email,
                hash_password,
                role,
            ),
        )
        mysql.connection.commit()
        session["name"] = request.form["name"]
        session["email"] = request.form["email"]
        return redirect(url_for("index"))


@app.route("/newdb", methods=["GET", "POST"])
def add_db():
    if session.get("role") != "lead":
        return "Forbidden", 403
    if request.method == "POST":
        db_name = request.form["dbname"]
        db_desc = request.form["dbdesc"]
        db_image = request.form["dbimage"]
        cursor = mysql.connection.cursor()

        try:
            # create new database for project
            cursor.execute("Create DATABASE %s;" % db_name)  # noqa: UP031 -- SQL identifier; query text unchanged
            # update created database info in robothistoric.TB_PROJECT table
            cursor.execute(
                "INSERT INTO robothistoric.TB_PROJECT ( Project_Id, Project_Name, "  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
                "Project_Desc, Project_Image, Created_Date, Last_Updated, "
                "Total_Executions, Recent_Pass_Perc, Overall_Pass_Perc) VALUES "
                "(0, '%s', '%s', '%s', NOW(), NOW(), 0, 0, 0);"
                % (db_name, db_desc, db_image)
            )
            # create tables in created database
            use_db(cursor, db_name)
            cursor.execute(
                "Create table TB_EXECUTION ( Execution_Id INT NOT NULL "
                "auto_increment primary key, Execution_Date DATETIME, Execution_Desc "
                "TEXT, Execution_Total INT, Execution_Pass INT, Execution_Fail INT, "
                "Execution_Time FLOAT, Execution_STotal INT, Execution_SPass INT, "
                "Execution_SFail INT, Execution_Skip INT, Execution_SSkip INT);"
            )
            cursor.execute(
                "Create table TB_SUITE ( Suite_Id INT NOT NULL "
                "auto_increment primary key, Execution_Id INT, Suite_Name TEXT, "
                "Suite_Status CHAR(4), Suite_Total INT, Suite_Pass INT, "
                "Suite_Fail INT, Suite_Time FLOAT, Suite_Skip INT, "
                "INDEX idx_suite_execution_id (Execution_Id));"
            )
            cursor.execute(
                "Create table TB_TEST ( Test_Id INT NOT NULL "
                "auto_increment primary key, Execution_Id INT, Test_Name TEXT, "
                "Test_Status CHAR(4), Test_Time FLOAT, Test_Error TEXT, "
                "Test_Comment TEXT, Test_Assigned_To TEXT, Test_ETA TEXT, "
                "Test_Review_By TEXT, Test_Issue_Type TEXT, Test_Tag TEXT, "
                "Test_Updated TEXT, "
                "INDEX idx_test_execution_id (Execution_Id));"
            )
            cursor.execute(
                "Create table TB_DELETION_LOG ( log_id INT NOT NULL "
                "auto_increment primary key, execution_id INT NOT NULL, "
                "deleted_at DATETIME DEFAULT CURRENT_TIMESTAMP, "
                "deleted_by VARCHAR(255), "
                "snapshot_execution_date DATETIME, "
                "snapshot_execution_desc TEXT, "
                "snapshot_execution_pass INT, "
                "snapshot_execution_fail INT, "
                "snapshot_execution_total INT, "
                "snapshot_execution_time FLOAT, "
                "snapshot_execution_stotal INT, "
                "snapshot_execution_spass INT, "
                "snapshot_execution_sfail INT, "
                "INDEX (execution_id), "
                "INDEX (deleted_at));"
            )
            mysql.connection.commit()
        except Exception as e:
            print(str(e))
        return redirect(url_for("index"))
    else:
        return render_template("newdb.html")


@app.route("/<db>/dashboard", methods=["GET"])
def dashboard(db):
    cursor = mysql.connection.cursor()
    use_db(cursor, db)

    cursor.execute("SELECT COUNT(Execution_Id) from TB_EXECUTION;")
    results_data = cursor.fetchall()
    cursor.execute("SELECT COUNT(Suite_Id) from TB_SUITE;")
    suite_results_data = cursor.fetchall()
    cursor.execute("SELECT COUNT(Test_Id) from TB_TEST;")
    test_results_data = cursor.fetchall()

    if (
        results_data[0][0] > 0
        and suite_results_data[0][0] > 0
        and test_results_data[0][0] > 0
    ):
        cursor.execute(
            "SELECT Execution_Pass, Execution_Fail, Execution_Total, Execution_Time from TB_EXECUTION order by Execution_Id desc LIMIT 1;"
        )
        last_exe_pie_data = cursor.fetchall()

        cursor.execute(
            "SELECT SUM(Execution_Pass), SUM(Execution_Fail), SUM(Execution_Total), COUNT(Execution_Id) from (SELECT Execution_Pass, Execution_Fail, Execution_Total, Execution_Id from TB_EXECUTION order by Execution_Id desc LIMIT 10) AS T;"
        )
        last_ten_exe_pie_data = cursor.fetchall()

        cursor.execute(
            "SELECT SUM(Execution_Pass), SUM(Execution_Fail), SUM(Execution_Total), COUNT(Execution_Id) from TB_EXECUTION order by Execution_Id desc;"
        )
        over_all_exe_pie_data = cursor.fetchall()

        cursor.execute(
            "SELECT Execution_Id, Execution_Pass, Execution_Fail, Execution_Time from TB_EXECUTION order by Execution_Id desc LIMIT 10;"
        )
        last_ten_data = cursor.fetchall()

        cursor.execute(
            "select execution_pass, ROUND(MIN(execution_pass),2), ROUND(AVG(execution_pass),2), ROUND(MAX(execution_pass),2) from TB_EXECUTION order by execution_id desc;"
        )
        execution_pass_data = cursor.fetchall()

        cursor.execute(
            "select execution_fail, ROUND(MIN(execution_fail),2), ROUND(AVG(execution_fail),2), ROUND(MAX(execution_fail),2) from TB_EXECUTION order by execution_id desc;"
        )
        execution_fail_data = cursor.fetchall()

        cursor.execute(
            "select execution_time, ROUND(MIN(execution_time),2), ROUND(AVG(execution_time),2), ROUND(MAX(execution_time),2) from TB_EXECUTION order by execution_id desc;"
        )
        execution_time_data = cursor.fetchall()

        return render_template(
            "dashboard.html",
            last_ten_data=last_ten_data,
            last_exe_pie_data=last_exe_pie_data,
            last_ten_exe_pie_data=last_ten_exe_pie_data,
            over_all_exe_pie_data=over_all_exe_pie_data,
            execution_pass_data=execution_pass_data,
            execution_fail_data=execution_fail_data,
            execution_time_data=execution_time_data,
            db_name=db,
        )

    elif results_data[0][0] > 0:
        # Execution data exists but no suite/test rows (e.g. roomba-synced project)
        return redirect(url_for("ehistoric", db=db))

    else:
        return redirect(url_for("redirect_url"))


@app.route("/<db>/ehistoric", methods=["GET"])
def ehistoric(db):
    cursor = mysql.connection.cursor()
    use_db(cursor, db)
    cursor.execute("SELECT * from TB_EXECUTION order by Execution_Id desc LIMIT 500;")
    data = cursor.fetchall()
    data = convert_utc_to_cst(data)
    return render_template("ehistoric.html", data=data, db_name=db)


@app.route("/<db>/deleted", methods=["GET"])
def deleted_runs(db):
    cursor = mysql.connection.cursor()
    use_db(cursor, db)
    cursor.execute(
        "SELECT execution_id, deleted_by, deleted_at, "
        "snapshot_execution_date, snapshot_execution_desc, "
        "snapshot_execution_total, snapshot_execution_pass, snapshot_execution_fail, "
        "snapshot_execution_time, snapshot_execution_stotal, "
        "snapshot_execution_spass, snapshot_execution_sfail "
        "FROM TB_DELETION_LOG ORDER BY deleted_at DESC"
    )
    data = cursor.fetchall()
    return render_template("deletedhistoric.html", data=data, db_name=db)


@app.route("/<db>/deleconf/<eid>", methods=["GET"])
def delete_eid_conf(db, eid):
    if session.get("role") != "lead":
        return "Forbidden", 403
    return render_template("deleconf.html", db_name=db, eid=eid)


@app.route("/<db>/edelete/<eid>", methods=["GET"])
def delete_eid(db, eid):
    if session.get("role") != "lead":
        return "Forbidden", 403
    cursor = mysql.connection.cursor()
    try:
        t_start = time.monotonic()
        use_db(cursor, db)
        # write audit snapshot before deleting
        cursor.execute(
            "INSERT INTO TB_DELETION_LOG "
            "(execution_id, deleted_by, snapshot_execution_date, snapshot_execution_desc, "
            "snapshot_execution_pass, snapshot_execution_fail, snapshot_execution_total, "
            "snapshot_execution_time, snapshot_execution_stotal, snapshot_execution_spass, snapshot_execution_sfail) "
            "SELECT Execution_Id, %s, Execution_Date, Execution_Desc, "
            "Execution_Pass, Execution_Fail, Execution_Total, "
            "Execution_Time, Execution_STotal, Execution_SPass, Execution_SFail "
            "FROM TB_EXECUTION WHERE Execution_Id=%s",
            (session.get("email"), eid),
        )
        if cursor.rowcount == 0:
            # execution already deleted or never existed
            mysql.connection.rollback()
            return redirect(url_for("ehistoric", db=db))
        t = time.monotonic()
        t_audit = t - t_start

        cursor.execute("DELETE FROM TB_EXECUTION WHERE Execution_Id=%s", (eid,))
        rows_exec = cursor.rowcount
        t_exec = time.monotonic() - t
        t = time.monotonic()
        cursor.execute("DELETE FROM TB_SUITE WHERE Execution_Id=%s", (eid,))
        rows_suite = cursor.rowcount
        t_suite = time.monotonic() - t
        t = time.monotonic()
        cursor.execute("DELETE FROM TB_TEST WHERE Execution_Id=%s", (eid,))
        rows_test = cursor.rowcount
        t_test = time.monotonic() - t
        t = time.monotonic()

        cursor.execute(
            "SELECT Execution_Pass, Execution_Total from TB_EXECUTION ORDER BY Execution_Id DESC LIMIT 1;"
        )
        data = cursor.fetchall()
        cursor.execute("SELECT COUNT(*) from TB_EXECUTION;")
        exe_data = cursor.fetchall()

        try:
            if data[0][0] > 0:
                recent_pass_perf = float(f"{data[0][0] / data[0][1] * 100:.2f}")
            else:
                recent_pass_perf = 0
        except Exception:
            recent_pass_perf = 0

        cursor.execute(
            "UPDATE robothistoric.TB_PROJECT SET Total_Executions=%s, Last_Updated=now(), "
            "Recent_Pass_Perc=%s WHERE Project_Name=%s",
            (int(exe_data[0][0]), recent_pass_perf, db),
        )
        t_summary = time.monotonic() - t
        t = time.monotonic()
        mysql.connection.commit()
        t_commit = time.monotonic() - t
    except MySQLdb.Error:
        mysql.connection.rollback()
        app.logger.exception("edelete failed db=%s eid=%s", db, eid)
        return "Delete failed; no changes were saved", 500

    app.logger.info(
        "edelete db=%s eid=%s rows exec=%d suite=%d test=%d t_audit=%.3f t_exec=%.3f "
        "t_suite=%.3f t_test=%.3f t_summary=%.3f t_commit=%.3f total=%.3f",
        db,
        eid,
        rows_exec,
        rows_suite,
        rows_test,
        t_audit,
        t_exec,
        t_suite,
        t_test,
        t_summary,
        t_commit,
        time.monotonic() - t_start,
    )
    return redirect(url_for("ehistoric", db=db))


@app.route("/<db>/tmetrics", methods=["GET", "POST"])
def tmetrics(db):
    cursor = mysql.connection.cursor()
    use_db(cursor, db)
    if request.method == "POST":
        textField = request.form["textField"]
        rowField = request.form["rowField"]
        cursor.execute(
            "Update TB_TEST SET Test_Comment='%s' WHERE Test_Id=%s;"  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
            % (str(textField), str(rowField))
        )
        mysql.connection.commit()

    # Get last row execution ID
    cursor.execute(
        "SELECT Execution_Id from TB_EXECUTION order by Execution_Id desc LIMIT 1;"
    )
    data = cursor.fetchone()
    if data is None:
        return render_template("tmetrics.html", data=(), db_name=db)
    # Get testcase results of execution id (typically last executed)
    cursor.execute("SELECT * from TB_TEST WHERE Execution_Id=%s;" % data)  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
    data = cursor.fetchall()
    return render_template("tmetrics.html", data=data, db_name=db)


@app.route("/<db>/metrics/<eid>", methods=["GET"])
def metrics(db, eid):
    cursor = mysql.connection.cursor()
    use_db(cursor, db)
    # Get testcase results of execution id
    cursor.execute("SELECT * from TB_TEST WHERE Execution_Id=%s;" % eid)  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
    test_data = cursor.fetchall()
    # get suite results of execution id
    cursor.execute("SELECT * from TB_SUITE WHERE Execution_Id=%s;" % eid)  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
    suite_data = cursor.fetchall()
    # get project image
    cursor.execute(
        "SELECT Project_Image from robothistoric.TB_PROJECT WHERE Project_Name='%s';"  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
        % db
    )
    project_image = cursor.fetchall()
    # get execution info
    cursor.execute("SELECT * from TB_EXECUTION WHERE Execution_Id=%s;" % eid)  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
    exe_data = cursor.fetchall()
    return render_template(
        "metrics.html",
        suite_data=suite_data,
        test_data=test_data,
        project_image=project_image[0][0],
        exe_data=exe_data,
    )


@app.route("/<db>/tmetrics/<eid>", methods=["GET", "POST"])
def eid_tmetrics(db, eid):
    cursor = mysql.connection.cursor()
    use_db(cursor, db)
    if request.method == "POST":
        textField = request.form["textField"]
        rowField = request.form["rowField"]
        cursor.execute(
            "Update TB_TEST SET Test_Comment='%s' WHERE Test_Id=%s;"  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
            % (str(textField), str(rowField))
        )
        mysql.connection.commit()

    # Get testcase results of execution id (typically last executed)
    cursor.execute("SELECT * from TB_TEST WHERE Execution_Id=%s;" % eid)  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
    data = cursor.fetchall()
    return render_template("eidtmetrics.html", data=data, db_name=db)


@app.route("/<db>/failures/<eid>", methods=["GET", "POST"])
def eid_failures(db, eid):
    cursor = mysql.connection.cursor()
    use_db(cursor, db)
    if request.method == "POST":
        textField = request.form["textField"]
        rowField = request.form["rowField"]
        cursor.execute(
            "Update TB_TEST SET Test_Comment='%s' WHERE Test_Id=%s;"  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
            % (str(textField), str(rowField))
        )
        mysql.connection.commit()

    # Get testcase results of execution id (typically last executed)
    cursor.execute(
        "SELECT * from TB_TEST WHERE Execution_Id=%s and Test_Status='FAIL';" % eid  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
    )
    data = cursor.fetchall()
    return render_template("failures.html", data=data, db_name=db)


@app.route("/<db>/search", methods=["GET", "POST"])
def search(db):
    if request.method == "POST":
        search = request.form["search"]
        cursor = mysql.connection.cursor()
        use_db(cursor, db)
        cursor.execute(
            "SELECT * from TB_TEST WHERE Test_Name LIKE '%{name}%' OR Test_Status LIKE '%{name}%' OR Execution_Id LIKE '%{name}%' ORDER BY Execution_Id DESC LIMIT 10000;".format(  # noqa: S608, UP032 -- legacy query; parameterization out of scope for lint-only change
                name=search
            )
        )
        data = cursor.fetchall()
        return render_template("search.html", data=data, db_name=db)
    else:
        return render_template("search.html", db_name=db)


@app.route("/<db>/flaky", methods=["GET"])
def flaky(db):
    cursor = mysql.connection.cursor()
    use_db(cursor, db)
    cursor.execute(
        "SELECT Execution_Id from ( SELECT Execution_Id from TB_EXECUTION ORDER BY Execution_Id DESC LIMIT 5 ) as tmp ORDER BY Execution_Id ASC LIMIT 1;"
    )
    last_five = cursor.fetchall()
    if not last_five:
        return render_template("flaky.html", data=[], db_name=db)
    cursor.execute("SELECT COUNT(Execution_Id) from TB_EXECUTION;")
    lastID = cursor.fetchall()
    sql_query = (
        "SELECT Execution_Id, Test_Name, Test_Status from TB_TEST WHERE Execution_Id >= %s ORDER BY Execution_Id DESC;"  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
        % (str(last_five[0][0]))
    )
    one = int(lastID[0][0])
    two = int(lastID[0][0]) - 1
    three = int(lastID[0][0]) - 2
    four = int(lastID[0][0]) - 3
    five = int(lastID[0][0]) - 4
    cursor.execute(sql_query)
    data = cursor.fetchall()
    # print("==== Before Sorted Data ===")
    # print(data)
    sorted_data = sort_tests(data)
    # print("==== After Sorted Data ===")
    # print(sorted_data)
    return render_template(
        "flaky.html",
        data=sorted_data,
        db_name=db,
        build1=one,
        build2=two,
        build3=three,
        build4=four,
        build5=five,
    )


@app.route("/<db>/compare", methods=["GET", "POST"])
def compare(db):
    if request.method == "POST":
        eid_one = request.form["eid_one"]
        eid_two = request.form["eid_two"]
        cursor = mysql.connection.cursor()
        use_db(cursor, db)
        # fetch first eid tets results
        cursor.execute(
            "SELECT Execution_Id, Test_Name, Test_Status, Test_Time, Test_Error from TB_TEST WHERE Execution_Id=%s;"  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
            % eid_one
        )
        first_data = cursor.fetchall()
        # fetch second eid test results
        cursor.execute(
            "SELECT Execution_Id, Test_Name, Test_Status, Test_Time, Test_Error from TB_TEST WHERE Execution_Id=%s;"  # noqa: S608, UP031 -- legacy query; parameterization out of scope for lint-only change
            % eid_two
        )
        second_data = cursor.fetchall()
        # combine both tuples
        data = first_data + second_data
        sorted_data = sort_tests(data)
        return render_template(
            "compare.html", data=sorted_data, db_name=db, fb=eid_one, sb=eid_two
        )
    else:
        return render_template("compare.html", db_name=db)


def use_db(cursor, db_name):
    cursor.execute("USE %s;" % db_name)  # noqa: UP031 -- SQL identifier; query text unchanged


def sort_tests(data_list):
    out = {}
    for elem in data_list:
        try:
            out[elem[1]].extend(elem[2:])
        except KeyError:
            out[elem[1]] = list(elem)
    return [tuple(values) for values in out.values()]


def convert_utc_to_cst(items):
    """This method takes a list of tuples and converts any datetime to CST."""
    new_list = []
    for item in items:
        item_list = list(item)
        this_list = []
        for itemb in item_list:
            if isinstance(itemb, datetime.datetime):
                itemb = itemb.replace(tzinfo=datetime.UTC)
                conv_date = itemb.astimezone(CENTRAL)
                this_list.append(conv_date)
            else:
                this_list.append(itemb)
        new_list.append(tuple(this_list))
    return new_list


def main():

    args = parse_options()

    app.config["MYSQL_HOST"] = args.sqlhost
    app.config["MYSQL_PORT"] = int(args.sqlport)
    app.config["MYSQL_USER"] = args.username
    app.config["MYSQL_PASSWORD"] = args.password
    # This cause issues
    # app.config['MYSQL_CURSORCLASS'] = 'DictCursor'
    app.config["MYSQL_DB"] = "robothistoric"
    app.config["MYSQL_CHARSET"] = "utf8"
    app.config["auth_plugin"] = "mysql_native_password"
    mysql.init_app(app)

    letters = string.ascii_letters + string.digits
    salt = "".join(secrets.choice(letters) for i in range(12))
    app.secret_key = salt

    app.run(host=args.apphost)

"""
rollback_qe7617.py — Rollback for QE-7617

Drops only idx_suite_execution_id / idx_test_execution_id created by migrate_qe7617.py.
Equivalent indexes with other names are left in place.

Usage:
    python scripts/rollback_qe7617.py (--all | --db NAME [--db NAME ...]) [--dry-run]
        [--host HOST] [--port PORT] [--user USER]

The password is read from MYSQL_PWD or PASSWORD, otherwise prompted.
Requires migrate_qe7617.py in the same directory.
"""

import sys
import time

import MySQLdb

from migrate_qe7617 import (
    INDEXES,
    db_exists,
    get_connection,
    list_projects,
    parse_args,
    quote_ident,
)


def index_exists(cursor, db, table, name):
    cursor.execute(
        "SELECT COUNT(*) FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND INDEX_NAME = %s",
        (db, table, name),
    )
    return cursor.fetchone()[0] > 0


def drop_index(cursor, db, table, name, dry_run):
    sql = "ALTER TABLE %s.%s DROP INDEX %s, ALGORITHM=INPLACE, LOCK=NONE" % (  # noqa: UP031 -- SQL identifier; query text unchanged
        quote_ident(db),
        quote_ident(table),
        quote_ident(name),
    )
    if dry_run:
        print(f"  [DRY-RUN] drop {db}.{table} {name}")
        return
    start = time.monotonic()
    cursor.execute(sql)
    elapsed = time.monotonic() - start
    print(f"  [OK] dropped {db}.{table} {name} ({elapsed:.1f}s)")


def main():
    args = parse_args("QE-7617 Execution_Id index rollback")
    print(f"Connecting to MySQL at {args.host}:{args.port:d} as {args.user} ...")
    try:
        conn = get_connection(args)
    except MySQLdb.Error as exc:
        print(f"ERROR: Could not connect to MySQL: {exc}")
        sys.exit(1)

    cursor = conn.cursor()
    counts = {"ok": 0, "skip": 0, "warn": 0, "error": 0}
    try:
        projects, counts["warn"] = list_projects(cursor, args.db)
        for db in projects:
            if not db_exists(cursor, db):
                print(f"  [WARN] {db}: database does not exist")
                counts["warn"] += 1
                continue
            try:
                for table, name in INDEXES:
                    if index_exists(cursor, db, table, name):
                        drop_index(cursor, db, table, name, args.dry_run)
                        counts["ok"] += 1
                    else:
                        print(f"  [SKIP] {db}.{table} {name} not present")
                        counts["skip"] += 1
            except MySQLdb.Error as exc:
                print(f"  [ERROR] {db}: {exc}")
                counts["error"] += 1
    finally:
        cursor.close()
        conn.close()

    print(
        f"ok={counts['ok']:d} skip={counts['skip']:d} warn={counts['warn']:d} error={counts['error']:d}"
    )
    sys.exit(1 if counts["error"] else 0)


if __name__ == "__main__":
    main()

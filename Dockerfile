FROM python:3.14

# Install any needed packages
RUN apt-get update \
&&  rm -rf /var/lib/apt/lists/*

# Copy source and install locally so the build reflects local changes
COPY . /app
WORKDIR /app
RUN pip install .

ARG GIT_COMMIT=""
ARG BUILD_DATE=""
ENV GIT_COMMIT=${GIT_COMMIT} BUILD_DATE=${BUILD_DATE}

# Make port 5000 available to the world outside this container
EXPOSE 5000

# Run the rf-historic flask with argument to connect to db
# Below command is to run on local
# docker run -it -p 5000:5000 <docker_image> rfhistoric -s "localhost" -t 3306 -u "root" -p "password" -a "0.0.0.0"
CMD rfhistoric -s "${SQLHOST}" -t "${PORT}" -u "${USERNAME}" -p "${PASSWORD}" -a "${FLASKHOST}"

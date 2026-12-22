FROM postgres:15-alpine

# Scripts in this folder run once, the first time the data volume is empty
COPY init.sql /docker-entrypoint-initdb.d/init.sql

EXPOSE 5432

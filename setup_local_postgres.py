"""Provision the dedicated local Audit IQ database from an interactive terminal."""

from getpass import GetPassWarning, getpass
from pathlib import Path
import secrets
import sys
import warnings

import psycopg
from psycopg import sql


ENV_FILE = Path(__file__).resolve().with_name(".env")
ROLE = "audit_iq_app"
DATABASE = "audit_iq"
LOCAL = {"host": "localhost", "port": 5432, "connect_timeout": 5}


def main():
    if ENV_FILE.exists():
        raise ValueError(".env already exists. Use etl.py check-db with the existing settings.")
    if not sys.stdin.isatty():
        raise ValueError("Run this command in your own interactive PowerShell terminal.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        password = getpass("Local PostgreSQL administrator password (hidden): ")
        with psycopg.connect(**LOCAL, dbname="postgres", user="postgres",
                             password=password, autocommit=True) as admin:
            role_exists = admin.execute(
                """
                SELECT rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR
                       rolreplication OR rolbypassrls)
                       AND NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member = r.oid)
                FROM pg_roles r WHERE rolname = %s
                """,
                (ROLE,),
            ).fetchone()
            if role_exists is None:
                app_password = secrets.token_urlsafe(36)
                verifier = admin.pgconn.encrypt_password(
                    app_password.encode(), ROLE.encode(), b"scram-sha-256"
                ).decode()
                admin.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(ROLE), sql.Literal(verifier)
                ))
            elif role_exists[0]:
                app_password = getpass("Existing audit_iq_app password (hidden): ")
            else:
                raise ValueError("The existing audit_iq_app role has unexpected attributes or memberships.")
            exists = admin.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (DATABASE,)
            ).fetchone()
            if not exists:
                admin.execute("CREATE DATABASE audit_iq")
                admin.execute("REVOKE CONNECT, TEMPORARY ON DATABASE audit_iq FROM PUBLIC")
            admin.execute("GRANT CONNECT, CREATE ON DATABASE audit_iq TO audit_iq_app")
        with psycopg.connect(**LOCAL, dbname=DATABASE, user="postgres", password=password) as admin:
            admin.execute("GRANT USAGE, CREATE ON SCHEMA public TO audit_iq_app")
        with psycopg.connect(**LOCAL, dbname=DATABASE, user=ROLE, password=app_password) as app:
            app.execute("SELECT 1")

    # Quote the value for dotenv, including an existing password with special characters.
    quoted = app_password.replace("\\", "\\\\").replace("'", "\\'")
    with ENV_FILE.open("x", encoding="utf-8") as stream:
        stream.write(f"DB_HOST=localhost\nDB_PORT=5432\nDB_NAME={DATABASE}\nDB_USER={ROLE}\n"
                     f"DB_PASSWORD='{quoted}'\n")
    print("Audit IQ database and role verified. Local .env written.")


if __name__ == "__main__":
    try:
        main()
    except GetPassWarning:
        sys.exit("Secure password entry is unavailable. Run this in your own PowerShell terminal.")
    except (ValueError, FileExistsError) as exc:
        sys.exit(str(exc))
    except psycopg.Error:
        sys.exit("PostgreSQL setup failed. Verify the administrator password and localhost service.")

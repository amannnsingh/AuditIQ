"""Provision the dedicated reporting role from an interactive local terminal."""
from getpass import GetPassWarning, getpass
from pathlib import Path
import sys
import warnings

import psycopg
from psycopg import sql

ROLE = "audit_iq_reporting"
GRANTS = Path(__file__).resolve().parent / "sql" / "reporting_grants.sql"


def main():
    if not sys.stdin.isatty():
        raise ValueError("Run in an interactive PowerShell window.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        admin = getpass("Local PostgreSQL administrator password: ")
        with psycopg.connect(host="localhost", port=5432, dbname="audit_iq", user="postgres", password=admin) as db:
            existing = db.execute("""
                SELECT rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
                AND NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member = r.oid)
                FROM pg_roles r WHERE rolname = %s
            """, (ROLE,)).fetchone()
            if existing is None:
                first = getpass("New reporting password, at least 16 characters: ")
                if len(first) < 16 or first != getpass("Confirm reporting password: "):
                    raise ValueError("Password length or confirmation failed.")
                verifier = db.pgconn.encrypt_password(first.encode(), ROLE.encode(), b"scram-sha-256").decode()
                db.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}")
                           .format(sql.Identifier(ROLE), sql.Literal(verifier)))
            elif not existing[0]:
                raise ValueError("The existing reporting role has elevated attributes. Review it locally.")
            db.execute(GRANTS.read_text(encoding="utf-8-sig"), prepare=False)
            unsafe = db.execute("""
                SELECT has_schema_privilege('audit_iq_reporting','public','CREATE')
                    OR has_database_privilege('audit_iq_reporting',current_database(),'CREATE')
                    OR EXISTS (
                        SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                        WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f') AND (
                            (left(c.relname,3)<>'bi_' AND has_table_privilege('audit_iq_reporting',c.oid,'SELECT'))
                            OR has_table_privilege('audit_iq_reporting',c.oid,'INSERT,UPDATE,DELETE,TRUNCATE')
                        )
                    )
            """).fetchone()[0]
            if unsafe:
                raise ValueError("Existing direct or public grants allow unexpected access. Setup rolled back.")
    print("Reporting role ready. Use its password in the local Power BI Desktop Database credential dialog.")


if __name__ == "__main__":
    try:
        main()
    except (GetPassWarning, psycopg.Error):
        sys.exit("Reporting setup failed. Confirm the local administrator password and migration 010.")
    except ValueError as exc:
        sys.exit(str(exc))

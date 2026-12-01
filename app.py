"""Local Streamlit application for Audit IQ."""

import logging

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from src.database import database_engine
from src.ui import analytics, audit_configuration, data_management, investigation, performance, reports
from src.ui.components import select_scope, writes_allowed

PAGES = {
    "Executive Overview": ("overview", analytics.overview, ":material/dashboard:"),
    "Data Management": ("data-management", data_management.render, ":material/database:"),
    "Audit Configuration": ("audit-configuration", audit_configuration.render, ":material/tune:"),
    "Risk and Control Monitoring": ("risk-monitoring", analytics.monitoring, ":material/monitoring:"),
    "Investigation Workspace": ("investigation", investigation.render, ":material/fact_check:"),
    "Performance and Evaluation": ("evaluation", performance.render, ":material/query_stats:"),
    "Reports and Exports": ("reports", reports.render, ":material/download:"),
}
LOG = logging.getLogger("audit_iq.app")


def show(page):
    engine = None
    try:
        engine = database_engine()
        with engine.connect() as connection:
            scope, dataset, datasets = select_scope(connection)
            if notice := st.session_state.pop("app_notice", None):
                st.success(notice)
            page(engine, connection, scope, dataset, datasets)
    except SQLAlchemyError:
        st.error("PostgreSQL is unavailable or the workspace schema is incomplete. Check the service and run etl.py init-db.")
    except ValueError as exc:
        st.warning(str(exc))
    except (OSError, RuntimeError) as exc:
        LOG.warning("Local workspace action failed (%s)", type(exc).__name__)
        st.error("The local file or workspace operation could not be completed. Check the input or try again.")
    except Exception as exc:
        LOG.warning("Workspace encountered %s", type(exc).__name__)
        st.error("This view could not be completed. Check the local application logs.")
    finally:
        if engine is not None:
            engine.dispose()


def page_for(function):
    def page():
        show(function)
    return page


def main():
    st.set_page_config(page_title="Audit IQ", page_icon=":material/monitoring:", layout="wide")
    st.sidebar.markdown("## Audit IQ")
    st.sidebar.caption("Financial audit workspace · Local demo")
    if not writes_allowed():
        st.sidebar.info("Read-only session")
    pages = [
        st.Page(page_for(function), title=title, url_path=path, icon=icon, default=path == "overview")
        for title, (path, function, icon) in PAGES.items()
    ]
    st.session_state["risk_monitor_page"] = next(page for page in pages if page.url_path == "risk-monitoring")
    navigation = st.navigation(pages)
    navigation.run()


if __name__ == "__main__":
    main()

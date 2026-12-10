# Demo configuration only - do not use these secrets in production.
SECRET_KEY = "local-demo-only-change-me-0123456789abcdef"
SQLALCHEMY_DATABASE_URI = "postgresql://superset:superset@db:5432/superset"
FEATURE_FLAGS = {"DASHBOARD_NATIVE_FILTERS": True, "DASHBOARD_CROSS_FILTERS": True}
WTF_CSRF_ENABLED = False
TALISMAN_ENABLED = False
BABEL_DEFAULT_LOCALE = "de"
LANGUAGES = {"de": {"flag": "de", "name": "Deutsch"}, "en": {"flag": "us", "name": "English"}}

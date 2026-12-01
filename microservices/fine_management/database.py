from microservices.common import database_for

engine, Base, get_db = database_for("FINE_DATABASE_URL")

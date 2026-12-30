from clubhouse.database import connect, create_tables


def empty_database():
    database = connect(":memory:")
    create_tables(database)
    return database

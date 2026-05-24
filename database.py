import os
import mysql.connector
from mysql.connector import pooling
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", 3306))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "wms_billing")

# Create connection pool
_pool = None

def get_connection_pool():
    global _pool
    if _pool is None:
        try:
            # We first try to connect without database name to ensure we can create it if it doesn't exist
            _pool = mysql.connector.pooling.MySQLConnectionPool(
                pool_name="wms_pool",
                pool_size=5,
                host=DB_HOST,
                port=DB_PORT,
                user=DB_USER,
                password=DB_PASSWORD,
                database=DB_NAME
            )
        except mysql.connector.Error as err:
            # If the database does not exist, let's create a pool without database name
            if err.errno == mysql.connector.errorcode.ER_BAD_DB_ERROR:
                _pool = mysql.connector.pooling.MySQLConnectionPool(
                    pool_name="wms_pool",
                    pool_size=5,
                    host=DB_HOST,
                    port=DB_PORT,
                    user=DB_USER,
                    password=DB_PASSWORD
                )
            else:
                raise err
    return _pool

def get_connection():
    """Retrieve a connection from the pool."""
    pool = get_connection_pool()
    return pool.get_connection()

def execute_query(query, params=None, fetch=True, commit=False, connection=None):
    """
    Execute a query. If connection is provided, it does not close it.
    Otherwise, it opens a connection, executes, and closes it.
    """
    should_close = False
    if connection is None:
        connection = get_connection()
        # Ensure we are using the right database
        connection.database = DB_NAME
        should_close = True
        
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(query, params or ())
        
        result = None
        if fetch:
            result = cursor.fetchall()
        else:
            # For inserts/updates, return lastrowid or affected rows
            if query.strip().upper().startswith("INSERT"):
                result = cursor.lastrowid
            else:
                result = cursor.rowcount
                
        if commit and should_close:
            connection.commit()
            
        return result
    except Exception as e:
        if commit and should_close:
            connection.rollback()
        raise e
    finally:
        cursor.close()
        if should_close:
            connection.close()

def init_db(schema_path):
    """Read schema.sql and execute the commands to initialize the DB."""
    # First connect without specifying database to create database if not exists
    conn = mysql.connector.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD
    )
    cursor = conn.cursor()
    try:
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME}")
        conn.commit()
    finally:
        cursor.close()
        conn.close()

    # Reconnect to the database to run the schema definitions
    conn = mysql.connector.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME
    )
    cursor = conn.cursor()
    
    with open(schema_path, 'r', encoding='utf-8') as f:
        schema_sql = f.read()
        
    # Split by semicolon, filter comments and empty lines
    statements = []
    current_statement = []
    for line in schema_sql.split('\n'):
        # Strip comments
        stripped_line = line.strip()
        if not stripped_line or stripped_line.startswith('--'):
            continue
        current_statement.append(line)
        if stripped_line.endswith(';'):
            statements.append('\n'.join(current_statement))
            current_statement = []
            
    try:
        for statement in statements:
            if statement.strip():
                cursor.execute(statement)
        conn.commit()
        # Reset the connection pool to point to the correct DB now that it exists
        global _pool
        _pool = None
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        cursor.close()
        conn.close()

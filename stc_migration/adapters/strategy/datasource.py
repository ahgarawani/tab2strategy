"""POC SDS datasource provisioning through the deployed public REST contract.

Routing keywords were observed in the deployed vendor connection editor and
tested on this tenant; portability to other releases is not established.
"""

from dataclasses import dataclass
import re
from uuid import UUID

from stc_migration.adapters.strategy.model import require

SAFE_VALUE = re.compile(r"[A-Za-z0-9_.-]+\Z")


@dataclass(frozen=True)
class SDSPostgres:
    agent_id: str
    agent_name: str
    database: str
    host: str = "warehouse"
    port: int = 5432
    login_name: str = "STC_POC_PostgreSQL_RO"
    name: str = "STC_POC_PostgreSQL_SDS"

    def __post_init__(self):
        UUID(self.agent_id)
        for value in (self.agent_name, self.database, self.host, self.login_name, self.name):
            if not SAFE_VALUE.fullmatch(value):
                raise ValueError("SDS POC connection values must be simple identifiers")
        if not 1 <= self.port <= 65535:
            raise ValueError("Invalid PostgreSQL port")

    def connection_string(self):
        return (
            "DRIVER={MicroStrategy ODBC Driver for PostgreSQL Wire Protocol};"
            f"HOSTNAME={self.host};PORTNUMBER={self.port};DATABASE={self.database};"
            f"ENCRYPTIONMETHOD=0;USING_DGC_ID={self.agent_id};USING_DGC_NAME={self.agent_name};"
        )

    def test_body(self):
        return {
            "connectionString": self.connection_string(),
            "database": {
                "type": "postgre_sql",
                "login": {"username": self.login_name, "password": "sds-placeholder"},
            },
        }

    def datasource_body(self):
        return {
            "name": self.name,
            "description": "Independent read-only POC PostgreSQL warehouse via local SDS",
            "datasourceType": "normal",
            "dbms": {"id": "702780F3E3594D95AD4C85CE8F803306"},
            "database": {
                "embeddedConnection": {
                    "name": self.name + ".connection",
                    "connectionString": self.connection_string(),
                    "driverType": "odbc",
                    "executionMode": "synchronous",
                    "maxConnectionAttemptTime": 30,
                    "maxQueryExeTime": 120,
                    "parameterizedQueries": True,
                    "database": {
                        "type": "postgre_sql",
                        "version": "postgre_sql_90",
                        "embeddedLogin": {
                            "name": self.login_name,
                            "username": self.login_name,
                            "password": "sds-placeholder",
                        },
                    },
                }
            },
        }


def provision(conn, config):
    """Test before writing; reuse exact owned configuration, reject drift."""
    require(conn.post(endpoint="/api/datasources/connections/test", json=config.test_body()), {204})
    listing = require(conn.get(endpoint="/api/datasources"), {200}).json()
    matches = [d for d in listing["datasources"] if d["name"] == config.name]
    if len(matches) > 1:
        raise ValueError("Ambiguous existing POC datasource name")
    if matches:
        ds_id = matches[0]["id"]
        actual = require(conn.get(endpoint=f"/api/datasources/{ds_id}"), {200}).json()
        embedded = actual.get("database", {}).get("embeddedConnection", {})
        login = embedded.get("database", {}).get("embeddedLogin", embedded.get("embeddedLogin", {}))
        if (
            embedded.get("connectionString") != config.connection_string()
            or login.get("username") != config.login_name
        ):
            raise ValueError("Existing POC datasource differs; refusing to overwrite")
        return {"datasource_id": ds_id, "created": False, "connection_test_passed": True}
    response = require(conn.post(endpoint="/api/datasources", json=config.datasource_body()), {201})
    return {"datasource_id": response.json()["id"], "created": True, "connection_test_passed": True}

import duckdb
import pytest
from botocore.credentials import Credentials

import scigantic_bindingdb as bindingdb
from scigantic_bindingdb import auth, connection


@pytest.fixture(autouse=True)
def fresh_auth(monkeypatch):
    monkeypatch.setattr(auth, "_credentials", None)


def test_names_without_credentials_say_what_to_do(monkeypatch):
    monkeypatch.setattr(auth.Session, "get_credentials", lambda self: None)
    with pytest.raises(bindingdb.MissingCredentialsError, match="with_names=False"):
        bindingdb.chembl_bridge(reactant_set_id="50000001")


def test_secret_is_accepted_by_duckdb_and_scoped_to_chembl(monkeypatch):
    # A quote in a credential must not break, or break out of, the statement.
    monkeypatch.setattr(auth, "_credentials", Credentials("AKIA'TEST", "se'cret", "to'ken"))
    con = duckdb.connect()
    con.execute(auth.secret_sql())
    [(scope, text)] = con.execute("SELECT scope, secret_string FROM duckdb_secrets()").fetchall()
    assert scope == ["s3://scigantic-chembl"]
    assert "requester_pays=true" in text.lower()


def test_rotated_credentials_are_registered_and_our_own_bucket_stays_anonymous(monkeypatch):
    monkeypatch.setattr(connection, "_base_cons", {"r": duckdb.connect()})
    monkeypatch.setattr(connection, "_chembl_secrets", {})
    creds = Credentials("AKIAOLD", "s")
    monkeypatch.setattr(auth, "_credentials", creds)

    def secrets():
        return connection._get_base_connection("r").execute(
            "SELECT scope, secret_string FROM duckdb_secrets()"
        ).fetchall()

    connection._allow_chembl_reads("r")
    assert "AKIAOLD" in secrets()[0][1]
    creds.access_key = "AKIANEW"
    connection._allow_chembl_reads("r")
    [(scope, text)] = secrets()
    assert "AKIANEW" in text and scope == ["s3://scigantic-chembl"]

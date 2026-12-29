"""Signed access to the ChEMBL mirror, for chembl_bridge(with_names=True).

s3://scigantic-chembl is a Requester Pays bucket: S3 refuses anonymous
requests, and whoever makes a request pays for its data transfer (nothing for
a read from inside the bucket's own region). s3://scigantic-bindingdb itself
is open to anonymous reads, so nothing else in this package needs credentials.
"""

from __future__ import annotations

import threading

from botocore.credentials import Credentials
from botocore.session import Session

from ._constants import CHEMBL_BUCKET, REGION

_lock = threading.Lock()
_credentials: Credentials | None = None


class MissingCredentialsError(RuntimeError):
    """Raised when no AWS credentials are configured."""


def _resolve_credentials() -> Credentials:
    # Kept for the life of the process: botocore refreshes temporary
    # credentials (an IAM role, SSO) on this object as they expire, so callers
    # must ask it for a frozen copy each time rather than hold on to one.
    global _credentials
    with _lock:
        if _credentials is None:
            _credentials = Session().get_credentials()
        if _credentials is None:
            raise MissingCredentialsError(
                "s3://scigantic-chembl is a Requester Pays bucket, so chembl_bridge() needs "
                "AWS credentials; the account they belong to pays any data transfer. "
                "Run `aws configure`, or set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY. "
                "Reads from inside us-east-1 have no transfer charge. "
                "with_names=False skips that bucket and needs no credentials."
            )
        return _credentials


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def secret_sql() -> str:
    """DuckDB statement registering the caller's credentials for the mirror."""
    frozen = _resolve_credentials().get_frozen_credentials()
    token = f", SESSION_TOKEN {_quote(frozen.token)}" if frozen.token else ""
    return (
        "CREATE OR REPLACE SECRET scigantic_chembl (TYPE s3, PROVIDER config, "
        f"KEY_ID {_quote(frozen.access_key)}, SECRET {_quote(frozen.secret_key)}{token}, "
        f"REGION '{REGION}', REQUESTER_PAYS true, SCOPE 's3://{CHEMBL_BUCKET}')"
    )

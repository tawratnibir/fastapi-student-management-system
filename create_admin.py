import argparse
import getpass
import sys
from uuid import uuid4

from pydantic import ValidationError

from app.auth import hash_password
from app.auth_schemas import UserInDB, UserRegister, UserRole
from app.user_storage import add_user, find_user_by_email


def main() -> int:
    """Interactively create the first or an additional admin account."""
    parser = argparse.ArgumentParser(description="Create an API admin account")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True, dest="full_name")
    parser.add_argument(
        "--disable-2fa",
        action="store_true",
        help="Create admin with email 2FA disabled",
    )
    args = parser.parse_args()

    if find_user_by_email(args.email) is not None:
        print("An account with that email already exists.", file=sys.stderr)
        return 1

    password = getpass.getpass("Admin password (minimum 8 characters): ")
    confirmation = getpass.getpass("Confirm admin password: ")
    if password != confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 1

    try:
        validated = UserRegister(
            email=args.email,
            full_name=args.full_name,
            password=password,
        )
    except ValidationError as exc:
        print(exc, file=sys.stderr)
        return 1

    admin = UserInDB(
        id=str(uuid4()),
        email=validated.email,
        full_name=validated.full_name,
        hashed_password=hash_password(validated.password),
        role=UserRole.admin,
        is_active=True,
        is_verified=True,
        two_factor_enabled=not args.disable_2fa,
        token_version=0,
    )
    add_user(admin.model_dump(mode="json"))
    print(f"Admin account created for {admin.email}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

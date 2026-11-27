"""
make_passwords.py - makes scrambled (hashed) passwords for the 3 test users.
It does NOT touch the database. It only prints SQL lines for you to run.
"""
from werkzeug.security import generate_password_hash

test_users = [
    ("admin@rlims.edu", "admin123"),
    ("staff@rlims.edu", "staff123"),
    ("researcher@rlims.edu", "research123"),
]

for email, plain_password in test_users:
    scrambled = generate_password_hash(plain_password)
    print(f"UPDATE users SET password_hash = '{scrambled}' WHERE email = '{email}';")
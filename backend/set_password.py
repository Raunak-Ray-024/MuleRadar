"""Create a user, or set / reset a password.
   python set_password.py <username> [admin|analyst]
The role is needed only when the user does not exist yet. The password is typed hidden and never stored in plain text."""
import getpass, os, sqlite3, sys
from auth import _init, hash_password

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "muleradar.db")
if len(sys.argv) < 2:
    sys.exit(__doc__)
user, role = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
if role not in (None, "admin", "analyst"):
    sys.exit("Role must be admin or analyst.")
_init(DB)
pw = getpass.getpass("New password (at least 8 characters): ")
if len(pw) < 8 or pw != getpass.getpass("Repeat password: "):
    sys.exit("Passwords must match and be at least 8 characters.")
con = sqlite3.connect(DB)
row = con.execute("SELECT username FROM users WHERE lower(username)=lower(?)", (user,)).fetchone()
if row:
    con.execute("UPDATE users SET pw_hash=?, session_hash=NULL, session_exp=NULL WHERE username=?", (hash_password(pw), row[0]))
    if role:
        con.execute("UPDATE users SET role=? WHERE username=?", (role, row[0]))
    print(f"Password updated for {row[0]}.")
else:
    if not role:
        sys.exit("New user: give a role, for example: python set_password.py raunak admin")
    con.execute("INSERT INTO users (username, role, pw_hash) VALUES (?,?,?)", (user, role, hash_password(pw)))
    print(f"User {user} created as {role}.")
con.commit(); con.close()
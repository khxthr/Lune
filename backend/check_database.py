"""Check a MongoDB link before you give it to Render. Run: .venv/bin/python check_database.py

The link stays on this computer. It is not shown, saved or sent anywhere except to MongoDB."""
import re
import shutil
import subprocess
from getpass import getpass
from urllib.parse import quote_plus, unquote_plus

from pymongo import MongoClient
from pymongo.errors import ConfigurationError, InvalidURI, OperationFailure, PyMongoError


def stop(message):
    raise SystemExit(f'\nPROBLEM: {message}')


def tidy(raw):
    """Return (link, username, password, host), or stop with the reason."""
    link = re.sub(r'\s+', '', raw).strip('"\'“”‘’')
    if link.startswith('MONGO_URI='):
        link = link[len('MONGO_URI='):].strip('"\'')
    m = re.match(r'(mongodb(?:\+srv)?://)(.*)$', link)
    if not m:
        stop('This is not a MongoDB link. It must start with mongodb+srv://')
    scheme, rest = m.groups()
    if '@' not in rest:
        stop('There is no @ in the link. It must look like mongodb+srv://USERNAME:PASSWORD@lune...')
    login, tail = rest.rsplit('@', 1)
    if ':' not in login:
        stop('There is no : between the username and the password.')
    user, password = login.split(':', 1)
    if 'db_password' in password:
        stop('The link still says <db_password>. Put your real password there.')
    if re.search('[<>]', user) or (password.startswith('<') and password.endswith('>')):
        print('Note: removed the < and > around the username or password.')
        user = user.strip('<>')
        if password.startswith('<') and password.endswith('>'):
            password = password[1:-1]
    if not user or not password:
        stop('The username or the password is empty.')
    host = re.split(r'[/?]', tail)[0]
    if 'xxxxx' in host or 'abc12' in host:
        stop("This is the example link from the chat. Copy your own from MongoDB's Connect button.")
    # Symbols must be encoded inside a link. Leave the ones that already are.
    user, password = unquote_plus(user.replace('+', '%2B')), unquote_plus(password.replace('+', '%2B'))
    return f'{scheme}{quote_plus(user)}:{quote_plus(password)}@{tail}', user, password, host


def connect(link):
    options = {'serverSelectionTimeoutMS': 10000}
    if link.startswith('mongodb+srv://'):
        try:  # Python from python.org has no certificates of its own on a Mac
            from pip._vendor import certifi
            options['tlsCAFile'] = certifi.where()
        except ImportError:
            pass
    return MongoClient(link, **options)


def main():
    print('Paste your MongoDB link and press Enter. Nothing will appear as you paste; that is normal.')
    link, user, password, host = tidy(getpass('Link: '))
    print(f'\nUsername in the link: {user}\nDatabase address:     {host}\nPassword length:      {len(password)}')
    print('Connecting...')
    try:
        db = connect(link)['lune_db']
        db.command('ping')
        db.connection_check.create_index('x')
        db.connection_check.drop()
    except OperationFailure as e:
        text = str((e.details or {}).get('errmsg') or e)
        if e.code in (18, 8000) and 'auth' in text.lower():
            stop('MongoDB says the username or password is wrong.\n'
                 f'Check that "{user}" is exactly the name under Database Users, and set its password again.')
        stop(f'MongoDB accepted the login but refused the work (code {e.code}): {text}')
    except (InvalidURI, ConfigurationError) as e:
        stop(f'The link is not valid: {str(e).replace(password, "***")}')
    except PyMongoError as e:
        text = str(e)
        if 'CERTIFICATE' in text.upper():
            stop('This computer could not check the security certificate.')
        stop('Could not reach the database. Check that your current IP address is in the IP Access List.\n'
             f'({type(e).__name__})')
    print('\nIT WORKS. Lune can use this link.')
    if shutil.which('pbcopy'):
        subprocess.run(['pbcopy'], input=link.encode(), check=True)
        print('The working link is copied. In Render, open Environment and paste it as MONGO_URI.')


if __name__ == '__main__':
    main()

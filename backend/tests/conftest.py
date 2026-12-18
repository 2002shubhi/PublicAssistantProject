import os

# Tests must not depend on a developer's local .env file.
os.environ['NERD_SKIP_DOTENV'] = '1'

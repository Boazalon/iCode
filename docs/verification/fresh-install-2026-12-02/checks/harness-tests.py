import unittest
from unittest.mock import patch
with patch('dotenv.load_dotenv'), patch('requests.sessions.Session.send', side_effect=AssertionError('Network disabled')):
    result = unittest.TextTestRunner().run(unittest.defaultTestLoader.discover('tests'))
raise SystemExit(not result.wasSuccessful())

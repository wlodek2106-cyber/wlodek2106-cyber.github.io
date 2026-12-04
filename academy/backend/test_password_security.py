import hashlib
import unittest
from security import hash_password, verify_password, needs_rehash, new_session, session_digest

class PasswordSecurityTests(unittest.TestCase):
    def test_existing_password_hash(self):
        password = "test-only-password"
        salt = bytes(range(16))
        legacy = salt.hex() + ":" + hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32).hex()
        self.assertTrue(verify_password(password, legacy))
        self.assertFalse(verify_password("incorrect", legacy))
        self.assertTrue(needs_rehash(legacy))

    def test_current_hash(self):
        password = "test-only-password"
        first, second = hash_password(password), hash_password(password)
        self.assertNotEqual(first, second)
        self.assertFalse(needs_rehash(first))
        self.assertTrue(verify_password(password, first))
        self.assertFalse(verify_password("incorrect", first))

    def test_invalid_hash(self):
        for value in (None, "", "scrypt-v3:aa:bb", "scrypt-v2:aa:bb"):
            self.assertFalse(verify_password("test-only-password", value))
        with self.assertRaises(ValueError):
            hash_password("short")

    def test_session_digest(self):
        token, digest = new_session()
        self.assertEqual(digest, session_digest(token))
        self.assertNotEqual(token, digest)

if __name__ == "__main__":
    unittest.main()

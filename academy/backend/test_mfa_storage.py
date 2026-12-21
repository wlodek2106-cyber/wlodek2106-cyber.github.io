import os
import unittest
from unittest.mock import patch
from cryptography.fernet import Fernet
from mfa import new_secret, code_at
from mfa_storage import encrypt_secret, decrypt_secret, PREFIX

class MFAStorageTests(unittest.TestCase):
    def setUp(self):
        self.key = Fernet.generate_key().decode("ascii")
        self.secret = new_secret()

    def test_roundtrip_and_random_ciphertext(self):
        with patch.dict(os.environ, {"ACADEMY_MFA_ENCRYPTION_KEY":self.key}):
            first = encrypt_secret(self.secret)
            second = encrypt_secret(self.secret)
            self.assertTrue(first.startswith(PREFIX))
            self.assertNotEqual(first, second)
            self.assertNotIn(self.secret, first)
            self.assertEqual(decrypt_secret(first), self.secret)
            self.assertEqual(code_at(decrypt_secret(first), 1), code_at(self.secret, 1))

    def test_legacy_read(self):
        self.assertEqual(decrypt_secret(self.secret), self.secret)

    def test_missing_key_and_invalid_ciphertext_fail_closed(self):
        with patch.dict(os.environ, {"ACADEMY_MFA_ENCRYPTION_KEY":""}):
            with self.assertRaises(RuntimeError):
                encrypt_secret(self.secret)
        with patch.dict(os.environ, {"ACADEMY_MFA_ENCRYPTION_KEY":self.key}):
            encrypted = encrypt_secret(self.secret)
            with self.assertRaises(RuntimeError):
                decrypt_secret(PREFIX + "invalid")
        with patch.dict(os.environ, {"ACADEMY_MFA_ENCRYPTION_KEY":Fernet.generate_key().decode("ascii")}):
            with self.assertRaises(RuntimeError):
                decrypt_secret(encrypted)

if __name__ == "__main__":
    unittest.main()

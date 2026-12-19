import unittest

from .password import hash_password, verify_password


class PasswordVerificationTests(unittest.TestCase):
    def test_password_verification_distinguishes_match_from_mismatch(self):
        stored_password = hash_password("temporary-test-password")

        self.assertTrue(
            verify_password("temporary-test-password", stored_password)
        )
        self.assertFalse(verify_password("wrong-password", stored_password))


if __name__ == "__main__":
    unittest.main()

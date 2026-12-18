import unittest
from run import run, DOMAINS, FAULTS, STRATEGIES

class RecoveryTests(unittest.TestCase):
    def test_no_action(self):
        for d in DOMAINS:
            for s in STRATEGIES:
                self.assertTrue(run(d,"before_action",0,s)["recovered"])
    def test_irreversible(self):
        for s in STRATEGIES:
            self.assertFalse(run("email","after_remote",0,s)["recovered"])
    def test_duplicate(self):
        self.assertEqual(run("payments","lost_ack",0,"hybrid")["duplicate_actions"],0)
        self.assertEqual(run("payments","lost_ack",0,"compensation")["duplicate_actions"],1)
    def test_recovery_failure(self):
        self.assertFalse(run("crm","recovery_failure",0,"hybrid")["recovered"])
    def test_compensation(self):
        self.assertTrue(run("crm","after_remote",0,"compensation")["recovered"])
        self.assertFalse(run("crm","after_remote",0,"rollback")["recovered"])

if __name__ == "__main__":
    unittest.main()

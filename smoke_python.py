from developer import check

if __name__ == "__main__":
    files = {
        "main.py": "def double(n): return 2*n",
        "test_main.py": "import unittest, main\nclass Test(unittest.TestCase):\n def test_double(self): self.assertEqual(main.double(3),6)",
    }
    a = check(files)
    assert a.get("tests") == 1 and not a["issues"], a
    files["main.py"] = "def double(n): return n"
    b = check(files)
    assert b["issues"] and "AssertionError" in b["test_output"], b
    print("Python offline test runner passed")

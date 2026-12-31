import unittest

from subrecon import aggregator
from subrecon.sources import clean_host, in_scope


class CleanHostTests(unittest.TestCase):
    def test_strips_wildcard_and_whitespace(self):
        self.assertEqual(clean_host(" *.Example.COM "), "example.com")

    def test_strips_url_path_and_port(self):
        self.assertEqual(
            clean_host("https://api.example.com:8443/v1?a=1"), "api.example.com"
        )

    def test_rejects_garbage(self):
        self.assertEqual(clean_host("not a host"), "")
        self.assertEqual(clean_host(""), "")


class ScopeTests(unittest.TestCase):
    def test_same_domain(self):
        self.assertTrue(in_scope("example.com", "example.com"))

    def test_subdomain(self):
        self.assertTrue(in_scope("a.example.com", "example.com"))

    def test_suffix_lookalike(self):
        self.assertFalse(in_scope("notexample.com", "example.com"))
        self.assertFalse(in_scope("a.example.com.evil.com", "example.com"))


class AggregateTests(unittest.TestCase):
    def test_merges_and_filters(self):
        def fake_a(domain, timeout, session):
            return {"a.example.com", "b.example.com", "evil.com", "*.c.example.com"}

        def fake_b(domain, timeout, session):
            return {"A.EXAMPLE.COM", "d.example.com", "out.example.com.evil.com"}

        aggregator.SOURCES["fake_a"] = fake_a
        aggregator.SOURCES["fake_b"] = fake_b
        try:
            result = aggregator.aggregate(
                "example.com", sources=["fake_a", "fake_b"]
            )
        finally:
            aggregator.SOURCES.pop("fake_a", None)
            aggregator.SOURCES.pop("fake_b", None)

        self.assertEqual(
            result.hosts,
            {
                "a.example.com": {"fake_a", "fake_b"},
                "b.example.com": {"fake_a"},
                "c.example.com": {"fake_a"},
                "d.example.com": {"fake_b"},
            },
        )

    def test_source_error_isolated(self):
        def boom(domain, timeout, session):
            raise RuntimeError("boom")

        def ok(domain, timeout, session):
            return {"x.example.com"}

        aggregator.SOURCES["boom"] = boom
        aggregator.SOURCES["ok"] = ok
        try:
            result = aggregator.aggregate("example.com", sources=["boom", "ok"])
        finally:
            aggregator.SOURCES.pop("boom", None)
            aggregator.SOURCES.pop("ok", None)

        errors = {r.name: r.error for r in result.source_results}
        self.assertTrue(errors["boom"].startswith("RuntimeError"))
        self.assertIsNone(errors["ok"])
        self.assertEqual(result.hosts, {"x.example.com": {"ok"}})


if __name__ == "__main__":
    unittest.main()

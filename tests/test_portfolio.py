import unittest
from portfolio.core import review_batch, research_brief, audit_rows, parse_csv, csv_export

class PortfolioTests(unittest.TestCase):
    def test_reviews(self):
        r=review_batch(["Friendly staff and clean room","Dirty bathroom and rude staff","Near the station"])
        self.assertEqual(r["sentiment"],{"Positive":1,"Negative":1,"Neutral":1})
        self.assertEqual(r["themes"]["Cleanliness"],2)
    def test_negation(self):
        self.assertEqual(review_batch(["The room was not clean"])["rows"][0]["sentiment"],"Negative")
    def test_research_links(self):
        r=research_brief("demo",[{"title":"Sample","href":"https://example.org","body":"Sample evidence."},{"href":"javascript:alert(1)","body":"bad"},{"href":"https://example.org","body":"duplicate"}])
        self.assertEqual(len(r["sources"]),1)
        self.assertEqual(r["findings"][0]["source_id"],r["sources"][0]["id"])
        self.assertEqual(r["sources"][0]["published"],"Not provided")
    def test_research_empty(self):
        with self.assertRaises(ValueError): research_brief("demo",[])
    def test_audit(self):
        rows=parse_csv("id,amount,dept\nA,100,IT\nA,100,IT\nB,90000,\nC,wrong,HR")
        r=audit_rows(rows,"id","amount",500)
        self.assertEqual(r["flagged"],4)
        self.assertIn("Duplicate ID",r["rows"][0]["_flags"])
        self.assertIn("Above maximum",r["rows"][2]["_flags"])
        self.assertIn("Invalid numeric value",r["rows"][3]["_flags"])
    def test_iqr(self):
        r=audit_rows([{"amount":str(x)} for x in [100,101,102,103,10000]],numeric_column="amount")
        self.assertIn("IQR outlier",r["rows"][-1]["_flags"])
    def test_csv_formula_guard(self):
        self.assertIn("'=1+1",csv_export([{"data":"=1+1"}]))
    def test_bad_header(self):
        with self.assertRaises(ValueError): parse_csv("x,x\n1,2")
    def test_unknown_column(self):
        with self.assertRaises(ValueError): audit_rows([{"a":"1"}],id_column="missing")

if __name__=="__main__": unittest.main()

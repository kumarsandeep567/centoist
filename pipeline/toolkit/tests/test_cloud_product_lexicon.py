"""Cloud-product rows of the resume_eval skill lexicon (SageMaker, Bedrock, Lambda, Kubernetes, warehouses): the JD
side (jd_terms), the resume side (resume_skills), the match spans (rx_of), and no default content_lint wording rule.
Bedrock is a plain lexicon row like the others. Standard library only; no browser, no network, no private files."""
import builtins
import os
import sys
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.join(TK, "cli"), TK):
    if p not in sys.path:
        sys.path.insert(0, p)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import content_lint as cl  # noqa: E402
import resume_eval as rev  # noqa: E402

RESUME = "# N\n\n## Experience\n\n* Built a billing service on Amazon Bedrock, AWS Lambda and Amazon SageMaker\n"

# (lexicon name, lines that name the product)
PRODUCTS = [
    ("SageMaker", ["Experience with Amazon SageMaker", "SageMaker pipelines for model training"]),
    ("Bedrock", ["Experience with Amazon Bedrock", "AWS Bedrock", "aws bedrock knowledge bases",
                 "Google Vertex AI or Amazon Bedrock (either is fine)"]),
    ("Lambda", ["AWS Lambda functions behind API Gateway", "Serverless (Lambda, Step Functions)"]),
    ("Kubernetes", ["Kubernetes in production", "Run services on EKS or GKE", "k8s operators"]),
    ("Snowflake/BigQuery", ["Snowflake or BigQuery warehouses", "Amazon Redshift reporting"]),
]


def lex_has(name, line):
    return name in rev.jd_terms("Requirements:\n- " + line + "\n")[0]


class CloudProductRows(unittest.TestCase):
    def test_no_default_content_lint_rule(self):
        for _, lines in PRODUCTS:
            for jd in lines + [None, "Integrity is the bedrock of our culture."]:
                self.assertEqual(cl.resume_lint(RESUME, jd, "Acme"), [], jd)

    def test_each_product_line_matches_its_row(self):
        for name, lines in PRODUCTS:
            rx = rev.rx_of(name)
            for line in lines:
                with self.subTest(name=name, line=line):
                    self.assertIsNotNone(rx.search(line))
                    self.assertTrue(lex_has(name, line))
                    self.assertIn(name, rev.resume_skills(line))

    def test_jd_without_the_product(self):
        terms, _ = rev.jd_terms("Requirements:\n- Python and AWS\n- A great team\n")
        for name, _ in PRODUCTS:
            self.assertNotIn(name, terms)
        self.assertIn("AWS", terms)

    def test_resume_bullet_names_several_products(self):
        skills = rev.resume_skills("Deployed the summarizer on Amazon Bedrock with AWS Lambda tools and SageMaker evals.")
        for name in ("Bedrock", "Lambda", "SageMaker", "AWS"):
            self.assertIn(name, skills)

    def test_match_span_is_the_product_name(self):
        m = rev.rx_of("Bedrock").search("AWS services (S3, Lambda, Amazon Bedrock, ECS) on our platform")
        self.assertEqual(m.group(0), "Amazon Bedrock")
        text = "Used Amazon Bedrock first, later AWS Bedrock."
        self.assertEqual([x.group() for x in rev.rx_of("Bedrock").finditer(text)], ["Amazon Bedrock", "AWS Bedrock"])

    def test_plain_prose_is_not_a_product(self):
        for name, line in (("Lambda", "Our lambdas of choice are small."), ("Kubernetes", "We value peeks at the docs."),
                           ("SageMaker", "A sage maker of decisions."),
                           ("Bedrock", "Integrity is the bedrock of our culture."),
                           ("Bedrock", "Trust is the bedrock of everything we do.")):
            with self.subTest(name=name, line=line):
                self.assertFalse(lex_has(name, line))


if __name__ == "__main__":
    unittest.main()

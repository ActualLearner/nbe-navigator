import unittest

from django.test import TestCase


@unittest.skip("requires pgvector and real embeddings")
class HermeticRetrievalTests(TestCase):
    def test_retrieval_finds_correct_document(self):
        pass

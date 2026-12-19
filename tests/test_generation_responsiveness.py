"""A interface continua respondendo enquanto a geração reescreve PDFs.

Com dezenas de threads rodando o pypdf (Python puro) juntas, a thread da
interface esperava a vez do GIL e a janela ficava segundos sem responder.
"""
import threading
import time
import unittest
from unittest.mock import patch

from features.generator import pdf_links


class PypdfConcurrencyTest(unittest.TestCase):
    def test_only_a_few_threads_rewrite_pdfs_at_once(self):
        lock = threading.Lock()
        running = peak = 0

        def slow(*_args, **_kwargs):
            nonlocal running, peak
            with lock:
                running += 1
                peak = max(peak, running)
            time.sleep(0.05)
            with lock:
                running -= 1
            return 0

        with patch.object(pdf_links, "_inject_pdf_links", side_effect=slow):
            threads = [
                threading.Thread(target=pdf_links.inject_pdf_links,
                                 args=("x.pdf", {}, 100, 100), kwargs={"page_size_mm": (10, 10)})
                for _ in range(8)
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(peak, pdf_links.PYPDF_CONCURRENCY)

    def test_nothing_to_rewrite_does_not_wait_for_a_slot(self):
        with patch.object(pdf_links, "_inject_pdf_links") as rewrite:
            self.assertEqual(pdf_links.inject_pdf_links("x.pdf", {}, 100, 100), 0)
        rewrite.assert_not_called()


if __name__ == "__main__":
    unittest.main()

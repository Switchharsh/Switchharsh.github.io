"""Run with python -m unittest discover -s tests -v.

Requires beautifulsoup4, pypdf, pypdfium2 and Playwright.
Run only static checks with python tests/test_site.py ContentTests -v.
BrowserTests also require Chrome or Playwright Chromium; do not run them where
browser automation is prohibited. Set BROWSER_EXECUTABLE to override Chrome.
"""

import functools
import http.server
import os
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup
from pypdf import PdfReader
import pypdfium2
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
PAGES = ("index.html", "scanner.html")


class ContentTests(unittest.TestCase):
    def test_recruiter_actions_and_research_parity(self):
        soups = [BeautifulSoup((ROOT / name).read_text(encoding="utf-8"), "html.parser") for name in PAGES]
        for soup in soups:
            links = soup.select(".hero-actions a")
            self.assertEqual([link.get_text() for link in links], ["Industry work", "Research", "Download CV (PDF)", "Contact"])
            self.assertTrue(links[2].has_attr("download"))
            self.assertEqual(links[2]["href"], "downloads/harsh-khandelwal-cv.pdf")
            self.assertIn("November 2026, graded 1.0", soup.select_one(".lead").get_text())
            self.assertIn("March 2027", soup.select_one(".lead").get_text())
            self.assertNotIn("just handed in", soup.get_text())
            self.assertEqual(len(soup.select(".project-summary")), 6)
            self.assertEqual(len(soup.select("details.project-details")), 6)
            for details in soup.select("details.project-details"):
                self.assertEqual(details.find().name, "summary")
                self.assertFalse(details.has_attr("open"))
            for summary in soup.select(".project-summary"):
                self.assertLess(len(summary.get_text().split()), 65)
        for selector in (".project-summary", ".project-details"):
            self.assertEqual(
                [item.get_text(" ", strip=True) for item in soups[0].select(selector)],
                [item.get_text(" ", strip=True) for item in soups[1].select(selector)],
            )

    def test_public_cv_privacy(self):
        reader = PdfReader(ROOT / "downloads/harsh-khandelwal-cv.pdf")
        self.assertGreater(len(reader.pages), 0)
        self.assertLessEqual(len(reader.pages), 2)
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        self.assertIn("Harsh Khandelwal", text)
        self.assertIn("deharshkhandelwal@gmail.com", text)
        self.assertIn("Expert Copilot", text)
        self.assertFalse(reader.attachments)
        inspected = text + str(reader.metadata)
        for page in reader.pages:
            for reference in page.get("/Annots", []):
                annotation = reference.get_object()
                self.assertNotIn(annotation.get("/Subtype"), ("/FileAttachment", "/Widget"))
                action = annotation.get("/A")
                if action:
                    self.assertEqual(action.get("/S"), "/URI")
                    inspected += str(action.get("/URI", ""))
        self.assertNotRegex(inspected, r"(?i)tel:|C:\\|file:|/Users/|/JavaScript")
        self.assertNotRegex(inspected, r"\+\d[\d ()-]{8,}\d")
        self.assertNotRegex(inspected, r"(?<!\d)\d{11,}(?!\d)")

    def test_public_cv_a4_and_page_one_highlights(self):
        reader = PdfReader(ROOT / "downloads/harsh-khandelwal-cv.pdf")
        self.assertGreater(len(reader.pages), 0)
        self.assertLessEqual(len(reader.pages), 2)
        for number, page in enumerate(reader.pages, 1):
            with self.subTest(page=number):
                self.assertAlmostEqual(float(page.mediabox.width), 210 * 72 / 25.4, delta=1)
                self.assertAlmostEqual(float(page.mediabox.height), 297 * 72 / 25.4, delta=1)
        page_one = " ".join(reader.pages[0].extract_text().split())
        summary = page_one.split("Summary", 1)[1].split("Experience", 1)[0]
        self.assertIn("CT contributor", summary)
        self.assertIn("VLM3D", summary)
        self.assertIn("evidence verification", summary.lower())
        self.assertIn("first-place system among 37 teams", summary)
        self.assertIn("CLEF CheckThat! 2026", summary)
        self.assertIn("huggingface.co/suitch", page_one.split("Summary", 1)[0])
        uris = [reference.get_object().get("/A", {}).get("/URI")
                for reference in reader.pages[0].get("/Annots", [])]
        self.assertIn("https://huggingface.co/suitch", uris)

    def test_public_cv_preserves_experience_and_caveats(self):
        reader = PdfReader(ROOT / "downloads/harsh-khandelwal-cv.pdf")
        text = " ".join(" ".join(page.extract_text().split()) for page in reader.pages)
        for expected in ("Associate Consultant", "Java and SQL",
                         "process automation", "led a small delivery team",
                         "limited operational pilot", "company-wide rollout",
                         "prototype", "50,183", "+0.165 CRG", "0.7628",
                         "0.2023", "0.2787", "37.8%", "April 2027", "German B1",
                         "patient-grouped training, development and validation splits",
                         "checkpoint selection; not an independent held-out test"):
            with self.subTest(content=expected):
                self.assertIn(expected, text)

    def test_cv_machine_readability_and_hierarchy(self):
        path = ROOT / "downloads/harsh-khandelwal-cv.pdf"
        reader = PdfReader(path)
        with pypdfium2.PdfDocument(path) as document:
            for page_number, page in enumerate(reader.pages):
                extracted = page.extract_text()
                rendered_page = document[page_number]
                try:
                    text_page = rendered_page.get_textpage()
                    try:
                        alternate = text_page.get_text_range()
                        width, height = rendered_page.get_size()
                        for rectangle in range(text_page.count_rects()):
                            left, bottom, right, top = text_page.get_rect(rectangle)
                            self.assertGreaterEqual(left, 35)
                            self.assertLessEqual(right, width - 35)
                            self.assertGreaterEqual(bottom, 30)
                            self.assertLessEqual(top, height - 30)
                    finally:
                        text_page.close()
                finally:
                    rendered_page.close()
                for text in (extracted, alternate):
                    self.assertNotIn("\ufffd", text)
                    self.assertNotIn("Sept", text)
                required = (
                    ("Summary", "Experience", "Siemens Energy", "National Instruments",
                     "Institute of Microwaves", "Adnate IT Solutions", "Education", "Technical Skills")
                    if page_number == 0 else
                    ("Selected Publications", "Selected Research", "VLM3D: CT", "Claim2Source: Evidence",
                     "ReXGroundingCT: Locating", "PsyTrain: Virtual")
                )
                for text in (extracted, alternate):
                    positions = [text.index(term) for term in required]
                    self.assertEqual(positions, sorted(positions))
                sizes = []
                page.extract_text(visitor_text=lambda text, cm, tm, font, size:
                                  sizes.append(size) if text.strip() else None)
                self.assertGreaterEqual(min(sizes), 9.9)
                self.assertTrue(any(size >= 10.9 for size in sizes))
        plain = " ".join(page.extract_text() for page in reader.pages)
        for url in ("https://github.com/Switchharsh", "https://huggingface.co/suitch",
                    "https://linkedin.com/in/harsh-khandelwal", "https://arxiv.org/abs/2607.04043",
                    "https://arxiv.org/abs/2607.15875"):
            self.assertIn(url, plain)
        self.assertIn("equal contribution", plain)
        links = [reference.get_object().get("/A", {}).get("/URI")
                 for page in reader.pages for reference in page.get("/Annots", [])]
        for url in ("mailto:deharshkhandelwal@gmail.com", "https://arxiv.org/abs/2607.04043",
                    "https://arxiv.org/abs/2607.15875"):
            self.assertIn(url, links)
        self.assertIn("Associate Consultant, then Consultant", plain)

    def test_assets_anchors_and_semantics(self):
        for filename in PAGES:
            with self.subTest(page=filename):
                soup = BeautifulSoup((ROOT / filename).read_text(encoding="utf-8"), "html.parser")
                ids = [tag["id"] for tag in soup.select("[id]")]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertEqual(len(soup.select("h1")), 1)
                for tag in soup.select("[href], [src], [srcset]"):
                    for attribute in ("href", "src", "srcset"):
                        if attribute not in tag.attrs:
                            continue
                        url = urlsplit(tag[attribute])
                        if url.scheme or url.netloc:
                            continue
                        target = ROOT / unquote(url.path) if url.path else ROOT / filename
                        self.assertTrue(target.is_file(), str(target))
                        if url.fragment and target.suffix == ".html":
                            destination = BeautifulSoup(target.read_text(encoding="utf-8"), "html.parser")
                            self.assertIsNotNone(destination.find(id=unquote(url.fragment)), tag[attribute])
                for image in soup.select("img"):
                    self.assertTrue(image.get("alt"))
                    self.assertTrue(image.get("width") and image.get("height"))
                self.assertIsNotNone(soup.select_one('meta[property="og:image"]'))

    def test_work_content_matches_and_claims_are_scoped(self):
        soups = [BeautifulSoup((ROOT / name).read_text(encoding="utf-8"), "html.parser") for name in PAGES]
        highlights = [soup.select_one(".work-highlights").get_text(" ", strip=True) for soup in soups]
        self.assertEqual(highlights[0], highlights[1])
        for soup in soups:
            work = soup.select_one("#siemens-energy").get_text(" ", strip=True)
            self.assertIn("limited operational pilot", work)
            self.assertIn("Primary developer", work)
            self.assertNotIn("Shipping-list automation", work)
            self.assertNotIn("multi-agent", work)
            self.assertNotIn("several days", work)
            self.assertNotIn("multi-hour", work)
            self.assertIsNone(soup.select_one("#coco-recap"))
            self.assertIn("ERV — Early Risk Visibility", work)
            self.assertIn("Expert Copilot", work)
            self.assertIn("approved for company-wide rollout; deployment is pending", work)
            self.assertIn("not currently in active development", work)
            self.assertNotIn("2026 personal recap", work)
            self.assertNotIn("A glimpse of my development tooling", work)
            self.assertEqual(len(soup.select(".work-highlights article")), 3)
            self.assertLess(len(soup.select_one(".work-highlights").get_text(" ", strip=True).split()), 180)
            for article in soup.select(".work-highlights article"):
                self.assertIsNotNone(article.select_one(".tech-tags li"))

    def test_usage_card_removed(self):
        for filename in PAGES:
            with self.subTest(page=filename):
                soup = BeautifulSoup((ROOT / filename).read_text(encoding="utf-8"), "html.parser")
                self.assertIsNone(soup.select_one("#coco-recap, .coco-card"))
                self.assertNotIn("2,420 uses", soup.get_text())
                self.assertFalse(soup.select('[src*="coco-2026"], [href*="coco-2026"]'))

    def test_intro_order_navigation_and_adnate(self):
        for filename in PAGES:
            soup = BeautifulSoup((ROOT / filename).read_text(encoding="utf-8"), "html.parser")
            heading = soup.h1
            portrait = soup.select_one('img[src="images/portrait.jpg"]')
            self.assertIn(portrait, list(heading.next_elements))
            cv = soup.select_one('.hero-actions a[download]')
            self.assertIn(portrait, list(cv.next_elements))
            self.assertNotIn("\ufffd", soup.get_text())
            adnate = soup.find(string="Adnate IT Solutions, Jaipur").find_parent("li")
            self.assertIn("Java and SQL", adnate.get_text())
            self.assertIn("process automation", adnate.get_text())
            self.assertIn("led a team", adnate.get_text())
            self.assertEqual(adnate.h3.get_text(), "Associate Consultant \u2192 Consultant")
        scanner = BeautifulSoup((ROOT / "scanner.html").read_text(encoding="utf-8"), "html.parser")
        self.assertEqual(len(scanner.select(".tabs a")), 6)
        for number, (tab, label) in enumerate(zip(scanner.select(".tabs a"),
                ("About", "Research", "Experience", "Models", "Recognition", "Contact")), 1):
            self.assertEqual(tab.get_text(), f"S{number}{label}")
            self.assertEqual(tab["href"], f"#s{number}")
            self.assertEqual(tab["data-series"], str(number))
        main = scanner.select_one("main#report")
        self.assertEqual(main["tabindex"], "-1")
        self.assertEqual([child.get("class") for child in main.find_all(recursive=False)],
                         [["report-head"], ["viewer"], ["report-body"]])

    def test_clarified_facts_and_thesis_scope(self):
        for filename in PAGES:
            soup = BeautifulSoup((ROOT / filename).read_text(encoding="utf-8"), "html.parser")
            text = soup.get_text(" ", strip=True)
            for expected in ("Full-time from April 2027", "English C1, German B1",
                             "Working Student, Data Science & Process Automation",
                             "80% top-1 matching accuracy on held-out data",
                             "3,000–5,000 total dataset rows", "100 distinct error types",
                             "led evidence verification", "eight frozen encoders",
                             "volumetric and slice-based", "0.2023 to 0.2787",
                             "200 ReXGroundingCT validation cases with 381 findings",
                             "not an independent held-out test",
                             "Healthcare Hackathon Bayern, Erlangen",
                             "challenge partner: OTH Amberg-Weiden"):
                with self.subTest(page=filename, fact=expected):
                    self.assertIn(expected, text)
            for obsolete in ("German A2", "10 encoder", "0.280", "0.332", "11/53",
                             "11th of 53", "32% Dice", "unpublished candidate"):
                self.assertNotIn(obsolete, text)
        reader = PdfReader(ROOT / "downloads/harsh-khandelwal-cv.pdf")
        pdf_text = " ".join(" ".join(page.extract_text().split()) for page in reader.pages)
        for obsolete in ("10 3D image encoders", "0.280", "0.332", "+32%", "Primary contributor"):
            self.assertNotIn(obsolete, pdf_text)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(QuietHandler, directory=str(ROOT))
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.addClassCleanup(cls.thread.join)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        chrome = os.environ.get("BROWSER_EXECUTABLE", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        options = {"executable_path": chrome} if Path(chrome).is_file() else {}
        cls.browser = cls.playwright.chromium.launch(timeout=30_000, **options)
        cls.addClassCleanup(cls.browser.close)
        cls.screenshots = Path(tempfile.mkdtemp(prefix="portfolio-review-"))

    @classmethod
    def tearDownClass(cls):
        print(f"\nBrowser review screenshots: {cls.screenshots}")

    def setUp(self):
        self.context = self.browser.new_context(reduced_motion="reduce")
        # Keep browser checks deterministic without a third-party font dependency.
        self.context.route("https://fonts.googleapis.com/**", lambda route: route.abort())
        self.context.route("https://fonts.gstatic.com/**", lambda route: route.abort())
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))

    def tearDown(self):
        self.context.close()
        self.assertEqual(self.errors, [])

    def test_responsive_pages_and_images(self):
        for filename in PAGES:
            for width in (320, 390, 768, 1024, 1440):
                with self.subTest(page=filename, width=width):
                    self.page.set_viewport_size({"width": width, "height": 900})
                    response = self.page.goto(f"{self.base}/{filename}")
                    self.assertEqual(response.status, 200)
                    for selector in ("h1", "#siemens-energy", "footer"):
                        self.page.locator(selector).scroll_into_view_if_needed()
                        self.assertTrue(self.page.locator(selector).is_visible())
                        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                    self.page.locator("#siemens-energy").scroll_into_view_if_needed()
                    self.page.screenshot(path=str(self.screenshots / f"{filename}-{width}-work.png"))

    def test_mobile_intro_order_and_touch_targets(self):
        for filename in PAGES:
            for width in (320, 390, 768):
                with self.subTest(page=filename, width=width):
                    self.page.set_viewport_size({"width": width, "height": 900})
                    self.page.goto(f"{self.base}/{filename}")
                    heading = self.page.locator("h1").bounding_box()
                    actions = self.page.locator(".hero-actions").bounding_box()
                    portrait = self.page.locator('.portrait' if filename == "index.html" else '#viewer').bounding_box()
                    self.assertLess(heading["y"], portrait["y"])
                    self.assertLessEqual(actions["y"] + actions["height"], portrait["y"])
                    if filename == "scanner.html":
                        content = self.page.locator("#s1").bounding_box()
                        self.assertGreaterEqual(content["y"], portrait["y"] + portrait["height"])
                        controls = ".tabs a, .tool, .controls button, .controls input"
                    else:
                        controls = ".nav a"
                    for control in self.page.locator(controls + ", .hero-actions a, .view-switch").all():
                        self.assertGreaterEqual(control.bounding_box()["height"], 44)

    def test_saved_preference_maps_deep_links(self):
        self.page.goto(self.base)
        self.page.evaluate("localStorage.setItem('hk-view', 'scanner')")
        for source, destination in (("experience", "s3"), ("projects", "s2"), ("p-translation", "f-translation"), ("siemens-energy", "siemens-energy")):
            self.page.goto(f"{self.base}/?ref=portfolio#{source}")
            self.page.wait_for_url(f"**/scanner.html?ref=portfolio#{destination}")
            self.assertTrue(self.page.locator(f"#{destination}").is_visible())
            self.page.wait_for_function("id => { const rect = document.getElementById(id).getBoundingClientRect(); return rect.top >= 0 && rect.top < innerHeight; }", arg=destination)

    def test_switch_preserves_section_and_parameters(self):
        self.page.goto(f"{self.base}/index.html?ref=portfolio#experience")
        self.page.locator(".view-switch").click()
        self.page.wait_for_url("**/scanner.html?ref=portfolio#s3")
        self.page.locator(".view-switch").click()
        self.page.wait_for_url("**/index.html?ref=portfolio#experience")
        self.assertEqual(self.page.evaluate("localStorage.getItem('hk-view')"), "poster")
        self.page.reload()
        self.assertIn("index.html", self.page.url)

    def test_explicit_poster_and_unavailable_storage(self):
        self.page.goto(self.base)
        self.page.evaluate("localStorage.setItem('hk-view', 'scanner')")
        self.page.goto(f"{self.base}/?view=poster&ref=test#experience")
        self.page.wait_for_function("!location.search.includes('view=')")
        self.assertNotIn("scanner", self.page.url)
        self.assertIn("ref=test#experience", self.page.url)
        self.context.add_init_script("Object.defineProperty(window, 'localStorage', {get() {throw new Error('blocked');}})")
        self.page.goto(f"{self.base}/?view=poster&ref=blocked#experience")
        self.page.wait_for_function("!location.search.includes('view=')")
        self.assertIn("ref=blocked#experience", self.page.url)
        self.page.locator(".view-switch").click()
        self.page.wait_for_url("**/scanner.html?ref=blocked#s3")

    def test_keyboard_themes_and_scanner_controls(self):
        self.page.goto(f"{self.base}/scanner.html")
        self.page.keyboard.press("Tab")
        self.assertEqual(self.page.locator(":focus").get_attribute("class"), "skip-link")
        self.page.keyboard.press("Enter")
        self.assertTrue(self.page.url.endswith("#report"))
        self.page.locator("#theme").click()
        self.assertEqual(self.page.locator("html").get_attribute("data-theme"), "light")
        self.page.reload()
        self.assertEqual(self.page.locator("html").get_attribute("data-theme"), "light")
        self.page.locator("#siemens-energy").scroll_into_view_if_needed()
        self.page.screenshot(path=str(self.screenshots / "scanner-light-work.png"))
        self.page.locator("#theme").click()
        self.assertIsNone(self.page.locator("html").get_attribute("data-theme"))
        self.page.locator("#colour").click()
        self.assertEqual(self.page.locator("#colour").get_attribute("aria-pressed"), "true")
        self.page.locator("#wl").fill("80")
        self.assertEqual(self.page.locator("#wl-read").inner_text(), "W 460 L -40")
        self.page.locator('.tabs a[href="#s3"]').click()
        self.page.wait_for_function("document.querySelector('.tabs a[href=\"#s3\"]').getAttribute('aria-current') === 'location'")
        self.assertEqual(self.page.evaluate("getComputedStyle(document.documentElement).scrollBehavior"), "auto")

    def test_project_details_keyboard_and_cv_download(self):
        for filename in PAGES:
            self.page.goto(f"{self.base}/{filename}?view=poster")
            details = self.page.locator(".project-details").first
            details.locator("summary").focus()
            self.page.keyboard.press("Enter")
            self.assertTrue(details.evaluate("element => element.open"))
            self.page.keyboard.press("Enter")
            self.assertFalse(details.evaluate("element => element.open"))
            with self.page.expect_download() as download_info:
                self.page.get_by_role("link", name="Download CV (PDF)").click()
            self.assertEqual(download_info.value.suggested_filename, "harsh-khandelwal-cv.pdf")

    def test_no_javascript_content(self):
        with self.browser.new_context(java_script_enabled=False) as context:
            page = context.new_page()
            for filename in PAGES:
                page.goto(f"{self.base}/{filename}")
                self.assertEqual(page.locator(".work-highlights article").count(), 3)
                self.assertTrue(page.locator(".view-switch").get_attribute("href"))


if __name__ == "__main__":
    unittest.main()

from django.test import TestCase

from documents.services.html_to_markdown import html_to_markdown


class HtmlToMarkdownTests(TestCase):
    def test_empty_or_whitespace_html(self):
        self.assertEqual(html_to_markdown(""), "")
        self.assertEqual(html_to_markdown("   \n\t  "), "")
        self.assertEqual(html_to_markdown(None), "")

    def test_headings_conversion(self):
        html = "<h1>Main Title</h1><h2>Subtitle</h2><h3>Section</h3>"
        md = html_to_markdown(html)
        self.assertIn("# Main Title", md)
        self.assertIn("## Subtitle", md)
        self.assertIn("### Section", md)

    def test_bold_italic_formatting(self):
        html = (
            "<p>This is <b>bold</b> and <strong>strong</strong>, "
            "with <i>italic</i> and <em>emphasis</em>.</p>"
        )
        md = html_to_markdown(html)
        self.assertIn("**bold**", md)
        self.assertIn("**strong**", md)
        self.assertIn("*italic*", md)
        self.assertIn("*emphasis*", md)

    def test_links_conversion(self):
        html = (
            '<p>Visit <a href="https://nbe.gov.et">NBE Official</a> '
            'or <a href="">no href</a>.</p>'
        )
        md = html_to_markdown(html)

        self.assertIn("[NBE Official](https://nbe.gov.et)", md)
        self.assertIn("no href", md)

    def test_unordered_and_ordered_lists(self):
        html = """
        <ul>
            <li>Bullet 1</li>
            <li>Bullet 2</li>
        </ul>
        <ol>
            <li>Step 1</li>
            <li>Step 2</li>
        </ol>
        """
        md = html_to_markdown(html)
        self.assertIn("- Bullet 1", md)
        self.assertIn("- Bullet 2", md)
        self.assertIn("1. Step 1", md)
        self.assertIn("2. Step 2", md)

    def test_nested_lists(self):
        html = """
        <ul>
            <li>Parent 1
                <ul>
                    <li>Child 1.1</li>
                    <li>Child 1.2</li>
                </ul>
            </li>
            <li>Parent 2</li>
        </ul>
        """
        md = html_to_markdown(html)
        self.assertIn("- Parent 1", md)
        self.assertIn("  - Child 1.1", md)
        self.assertIn("  - Child 1.2", md)
        self.assertIn("- Parent 2", md)

    def test_tables_conversion(self):
        html = """
        <table>
            <thead>
                <tr>
                    <th>Directive</th>
                    <th>Year</th>
                </tr>
            </thead>
            <tbody>
                <tr>
                    <td>Banking Act</td>
                    <td>2024</td>
                </tr>
                <tr>
                    <td>FX Rule</td>
                    <td>2025</td>
                </tr>
            </tbody>
        </table>
        """
        md = html_to_markdown(html)
        self.assertIn("| Directive | Year |", md)
        self.assertIn("| --- | --- |", md)
        self.assertIn("| Banking Act | 2024 |", md)
        self.assertIn("| FX Rule | 2025 |", md)

    def test_strips_script_style_svg(self):
        html = """
        <div>
            <script>alert('malicious')</script>
            <style>body { color: red; }</style>
            <svg><path d="M0 0"/></svg>
            <p>Clean text only.</p>
        </div>
        """
        md = html_to_markdown(html)
        self.assertNotIn("alert", md)
        self.assertNotIn("color: red", md)
        self.assertNotIn("svg", md)
        self.assertEqual(md, "Clean text only.")

    def test_messy_nested_spans_and_divs(self):
        html = """
        <div class="content-wrapper">
            <span style="font-size: 14px;">
                <span class="highlight">Important notice:</span>
                <span>All banks must comply.</span>
            </span>
        </div>
        """
        md = html_to_markdown(html)
        self.assertEqual(md, "Important notice: All banks must comply.")

    def test_code_blocks_and_inline_code(self):
        html = """
        <p>Run <code>python manage.py runserver</code> to start.</p>
        <pre><code>def hello():
    print("world")</code></pre>
        """
        md = html_to_markdown(html)
        self.assertIn("`python manage.py runserver`", md)
        self.assertIn('```\ndef hello():\n    print("world")\n```', md)

    def test_nested_mixed_lists(self):
        html = """
        <ul>
            <li>Item 1
                <ol>
                    <li>Sub-item 1.1</li>
                    <li>Sub-item 1.2</li>
                </ol>
            </li>
            <li>Item 2</li>
        </ul>
        """
        md = html_to_markdown(html)
        self.assertIn("- Item 1", md)
        self.assertIn("  1. Sub-item 1.1", md)
        self.assertIn("  2. Sub-item 1.2", md)
        self.assertIn("- Item 2", md)

    def test_table_with_linebreaks_and_ragged_cells(self):
        html = """
        <table>
            <tr><th>Header A</th><th>Header B</th><th>Header C</th></tr>
            <tr><td>Cell 1<br/>Line 2</td><td>Cell 2</td></tr>
        </table>
        """
        md = html_to_markdown(html)
        self.assertIn("| Header A | Header B | Header C |", md)
        self.assertIn("| Cell 1 Line 2 | Cell 2 |  |", md)

    def test_blockquote_and_horizontal_rule(self):
        html = """
        <blockquote><p>Directive Quote</p></blockquote>
        <hr/>
        <p>Post rule content</p>
        """
        md = html_to_markdown(html)
        self.assertIn("> Directive Quote", md)
        self.assertIn("---", md)
        self.assertIn("Post rule content", md)

    def test_trafilatura_xml_preserves_headings_links_lists_and_tables(self):
        xml = """
        <doc fingerprint="abc123">
          <main>
            <head rend="h1">Directive on Minimum Capital Requirements</head>
            <p>Issued by the <ref target="https://nbe.gov.et">National Bank</ref>.</p>
            <p>
              All commercial banks must observe
              <hi rend="#b">mandatory liquidity ratios</hi>.
            </p>
            <head rend="h2">Key Rules</head>
            <list rend="ul">
              <item>Minimum capital of 5 billion ETB</item>
              <item>Reporting within 10 days</item>
            </list>
            <table>
              <row>
                <cell role="head">Institution</cell>
                <cell role="head">Requirement</cell>
              </row>
              <row>
                <cell>Commercial Banks</cell>
                <cell>5 Billion ETB</cell>
              </row>
              <row>
                <cell>Microfinance</cell>
                <cell>500 Million ETB</cell>
              </row>
            </table>
          </main>
          <comments/>
        </doc>
        """
        md = html_to_markdown(xml)
        self.assertIn("# Directive on Minimum Capital Requirements", md)
        self.assertIn("[National Bank](https://nbe.gov.et)", md)
        self.assertIn("**mandatory liquidity ratios**", md)
        self.assertIn("## Key Rules", md)
        self.assertIn("- Minimum capital of 5 billion ETB", md)
        self.assertIn("- Reporting within 10 days", md)
        self.assertIn("| Institution | Requirement |", md)
        self.assertIn("| --- | --- |", md)
        self.assertIn("| Commercial Banks | 5 Billion ETB |", md)
        self.assertIn("| Microfinance | 500 Million ETB |", md)
        self.assertNotIn("comments", md)

    def test_trafilatura_xml_ordered_list_and_italic(self):
        xml = """
        <doc>
          <main>
            <p>Steps to follow with <hi rend="#i">strict adherence</hi>:</p>
            <list rend="ol">
              <item>Submit application</item>
              <item>Await inspection</item>
            </list>
          </main>
        </doc>
        """
        md = html_to_markdown(xml)
        self.assertIn("*strict adherence*", md)
        self.assertIn("1. Submit application", md)
        self.assertIn("2. Await inspection", md)

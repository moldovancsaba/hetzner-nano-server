import importlib.util,pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location('factory_net',ROOT/'paperclip'/'factory'/'net.py')
net=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(net)
def parse(markup):
 parser=net.PageParser();parser.feed(markup);return parser
class ValuelessAttributeTests(unittest.TestCase):
 def test_a_meta_tag_with_no_property_value_does_not_stop_the_page_from_parsing(self):
  # html.parser reports a bare attribute as (name, None); that crashed the Playtomic research stage on about half of its runs.
  page=parse('<meta property><meta name><script type></script><meta property="og:title" content="Padel Club"><p>Court booking</p>')
  self.assertEqual(page.metadata,{'og:title':'Padel Club'})
  self.assertIn('Court booking',''.join(page.parts))
 def test_a_valueless_content_attribute_is_stored_as_empty_text(self):
  self.assertEqual(parse('<meta property="og:url" content>').metadata,{'og:url':''})
 def test_pages_with_complete_tags_parse_as_before(self):
  page=parse('<meta property="og:image" content="/club.png"><meta name="description" content="Indoor courts"><script type="application/ld+json">{}</script>')
  self.assertEqual(page.images[:1],['/club.png'])
  self.assertIn('Indoor courts',''.join(page.parts))
if __name__=='__main__':unittest.main()

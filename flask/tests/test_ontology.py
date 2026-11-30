import unittest

import ontology

OBO = '''format-version: 1.2
data-version: 2024-11-18

[Term]
id: SO:0000167
name: promoter
synonym: "promoter sequence" EXACT []

[Term]
id: SO:0001207
name: T7_RNA_Polymerase_Promoter
is_a: SO:0001204 ! Phage_RNA_Polymerase_Promoter

[Term]
id: SO:0001204
name: Phage_RNA_Polymerase_Promoter
synonym: "phage promoter" RELATED []
is_a: SO:0000167 ! promoter

[Term]
id: SO:0000999
name: old_term
is_obsolete: true

[Typedef]
id: part_of
name: part_of
'''


class ParseTests(unittest.TestCase):
    def test_terms_synonyms_and_parents_without_obsolete_terms(self):
        parsed = ontology.parse_obo(OBO)
        self.assertEqual(parsed['version'], '2024-11-18')
        self.assertEqual(sorted(parsed['terms']), ['SO:0000167', 'SO:0001204', 'SO:0001207'])
        self.assertEqual(parsed['terms']['SO:0000167']['synonyms'], ['promoter sequence'])
        self.assertEqual(parsed['terms']['SO:0001204']['related'], ['phage promoter'])
        self.assertEqual(parsed['terms']['SO:0001207']['parents'], ['SO:0001204'])


class HierarchyTests(unittest.TestCase):
    """Against the shipped so-hierarchy.json."""

    def test_names_ids_iris_and_aliases_resolve(self):
        for text in ['promoter', 'Promoter', 'SO:0000167', 'SO_0000167',
                     'http://identifiers.org/so/SO:0000167', 'http://purl.obolibrary.org/obo/SO_0000167']:
            self.assertEqual(ontology.resolve(text), 'SO:0000167', text)
        self.assertEqual(ontology.resolve('coding sequence'), 'SO:0000316')
        # SBOL marks RBSs ribosome_entry_site, not SO's "RBS" (Shine-Dalgarno)
        self.assertEqual(ontology.resolve('RBS'), 'SO:0000139')
        self.assertIsNone(ontology.resolve('not a role'))
        self.assertIsNone(ontology.resolve('SO:9999999'))

    def test_promoter_subclasses_include_t7_promoters(self):
        subclasses = ontology.descendants('SO:0000167')
        self.assertIn('SO:0001207', subclasses)
        self.assertNotIn('SO:0000167', subclasses)
        self.assertIn('SO:0000167', ontology.ancestors('SO:0001207'))

    def test_kind_of_names_the_common_role_above_a_rare_one(self):
        self.assertEqual(ontology.kind_of('http://identifiers.org/so/SO:0001207'), 'promoter')
        self.assertIsNone(ontology.kind_of('http://identifiers.org/so/SO:0000167'))
        self.assertIsNone(ontology.kind_of('http://wiki.synbiohub.org/wiki/Terms/igem#partType/Coding'))

    def test_expand_lists_subclasses_and_both_iri_forms(self):
        text = ontology.expand('promoter')
        self.assertIn('SO:0001207 T7_RNA_Polymerase_Promoter', text)
        self.assertIn('<http://identifiers.org/so/SO:0001207>', text)
        self.assertIn('<http://purl.obolibrary.org/obo/SO_0001207>', text)
        self.assertIn('?part sbol2:role ?role', text)

    def test_unknown_or_too_broad_terms_are_errors(self):
        with self.assertRaises(ValueError):
            ontology.expand('not a role')
        with self.assertRaisesRegex(ValueError, 'too broad'):
            ontology.expand('sequence_feature')


if __name__ == '__main__':
    unittest.main()

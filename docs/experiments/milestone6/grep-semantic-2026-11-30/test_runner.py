"""Check experiment bookkeeping on synthetic blocks, never the fixed questions."""

import unittest

from run_comparison import grep_input, grep_lookup, mark_hit


def block(number, text):
    return {"id":f"example.py:{number}-{number + text.count(chr(10))}",
            "path":"example.py","name":"synthetic", "start_line":number,
            "end_line":number + text.count(chr(10)),"hash":"synthetic", "text":text}


class TestComparisonBookkeeping(unittest.TestCase):
    def test_real_literal_grep_deduplicates_before_top_three_and_maps_original_lines(self):
        rows=[block(10,'needle\nneedle'),block(20,'needle'),block(30,'needle'),block(40,'needle')]
        result=grep_lookup('needle',grep_input(rows))
        self.assertEqual([row['start_line'] for row in result['matches']],[10,20,30])
        self.assertEqual(result['matched_lines'],5)
        self.assertEqual(result['distinct_matching_blocks'],4)
        self.assertEqual(result['matches'][0]['line_number'],10)

    def test_grep_is_case_sensitive_and_literal(self):
        rows=[block(1,'a.*b\naZZb\nA.*B')]
        result=grep_lookup('a.*b',grep_input(rows))
        self.assertEqual(result['matched_lines'],1)
        self.assertEqual(result['matches'][0]['line_number'],1)
        self.assertEqual(result['exit_code'],0)

    def test_no_match_is_a_valid_zero_hit_not_a_failed_process(self):
        result=grep_lookup('absent',grep_input([block(1,'present')]))
        self.assertEqual(result['exit_code'],1)
        self.assertEqual(result['matches'],[])
        self.assertFalse(mark_hit(result,['example.py:1-1'])['hit'])

    def test_hit_is_boolean_and_depends_on_a_marked_top_three_block(self):
        rows=[block(1,'x'),block(2,'x'),block(3,'x'),block(4,'x')]
        result=grep_lookup('x',grep_input(rows))
        self.assertFalse(mark_hit(result,['example.py:4-4'])['hit'])
        self.assertTrue(mark_hit(result,['example.py:1-1','example.py:2-2'])['hit'])
        self.assertIs(type(result['hit']),bool)


if __name__=='__main__':
    unittest.main()

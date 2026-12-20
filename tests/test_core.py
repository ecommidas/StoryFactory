from storyfactory.core import diagnose

def test_empty():
    result=diagnose('')
    assert result['word_count']==0 and result['sentence_count']==0 and result['notes']

def test_sentence_count():
    result=diagnose('Xin chào. Đây là một câu chuyện.')
    assert result['sentence_count']==2

"""Clean Markdown -> heading chunks -> Google embeddings -> cosine index."""
import hashlib
import math
import re
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = {}
LOCK = threading.Lock()

def chunks():
    text = (ROOT / 'data/support-guide.md').read_text(encoding='utf-8')
    text = text.replace('\r\n', '\n').strip()
    sections = re.split(r'(?m)^## ', text)[1:]
    result = []
    for section in sections:
        heading, body = section.split('\n', 1)
        source, title = heading.split('|', 1)
        result.append({'id': source.strip(), 'title': title.strip(), 'text': re.sub(r'\s+', ' ', body).strip()})
    return result

def cosine(left, right):
    if len(left) != len(right):
        raise ValueError('Embedding dimensions differ')
    denominator = math.sqrt(sum(x*x for x in left) * sum(y*y for y in right))
    return sum(x*y for x, y in zip(left, right)) / denominator if denominator else 0.0

def search_documents(query, provider):
    documents = chunks()
    digest = hashlib.sha256(str(documents).encode()).hexdigest()
    cache_key = (provider.embedding_model, digest)
    with LOCK:
        vectors = INDEX.get(cache_key)
    if vectors is None:
        # Only real embeddings are used. There is no keyword fallback disguised as RAG.
        vectors = provider.embed([d['title'] + '\n' + d['text'] for d in documents], 'RETRIEVAL_DOCUMENT')
        if len(vectors) != len(documents):
            raise ValueError('Incomplete document embeddings')
        with LOCK:
            INDEX[cache_key] = vectors
    question = provider.embed([query], 'RETRIEVAL_QUERY')[0]
    ranking = sorted(zip(documents, vectors), key=lambda pair: cosine(question, pair[1]), reverse=True)
    # Similarity is a ranking score, not a calibrated probability of correctness.
    return [{'id': d['id'], 'title': d['title'], 'text': d['text'],
             'score': round(cosine(question, v), 4)} for d, v in ranking[:3]]

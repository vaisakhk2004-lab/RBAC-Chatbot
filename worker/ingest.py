import io
import logging
from pathlib import Path
from docx import Document
from pypdf import PdfReader
from app.aws import client, embed_text
from app.vector import upsert
from app.config import settings
from app.db import connection_docs, audit
from app.observability import trace, initialize
import csv
logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
log=logging.getLogger(__name__)
initialize()
@trace('parser')
def parser(blob:bytes,suffix:str):
    suffix=suffix.lower()
    if suffix not in {'.pdf', '.docx', '.txt', '.md','.csv'}:
        raise ValueError(f"Unsupported file type: {suffix!r}")
    if suffix == '.docx':
        doc = Document(io.BytesIO(blob))
        return [(1,'\n'.join(p.text for p in doc.paragraphs))]
    if suffix == '.csv':
        text=blob.decode()
        chunks=['']
        for row in csv.DictReader(io.StringIO(text, newline='')):
            line = '; '.join(f"{k}: {v}" for k, v in row.items() if v)
            if chunks[-1] and len(chunks[-1]) + len(line) > 1100:
                chunks.append('')
            chunks[-1] += line + '\n'
        return [(1, c) for c in chunks if c]
    if suffix =='.pdf':
        reader=PdfReader(io.BytesIO(blob))
        return [(i+1,page.extract_text() or '')for i,page in enumerate(reader.pages)]
    return [(1, blob.decode('utf-8', errors='replace'))]

def chunking(text:str,overlap:int=180,chunk_size:int=1200):
    text=' '.join(text.split())
    context=0
    while context<len(text):
        yield text[context:context+chunk_size]
        if context+chunk_size>=len(text):
            break
        context+=chunk_size-overlap

@trace('process_s3_key')
def process_s3_key(key:str):
    with connection_docs() as conn:
        doc=conn.execute('SELECT * FROM documents WHERE s3_key=%s FOR UPDATE',(key,)).fetchone()
        if not doc or doc['status']=='ready':
            return
        if doc['status']  not in ('pending','failed'):
            return
        conn.execute("UPDATE documents SET status ='processing' WHERE id=%s",(doc['id'],))
    try:
        file=client('s3').get_object(Bucket=settings().BUCKET_NAME,Key=key)
        if file['ContentLength']>settings().MAX_UPLOAD_BYTES:
            raise ValueError('Upload too large')
        blob=file['Body'].read(settings().MAX_UPLOAD_BYTES+1)
        if  len(blob)>settings().MAX_UPLOAD_BYTES:
            raise ValueError('Upload too large')
        if Path(key).suffix.lower()=='.pdf'and not blob.startswith(b'%PDF'):
            raise ValueError('Invalid PDF file')
        if Path(key).suffix.lower()=='.docx'and not blob.startswith(b'PK\x03\x04'):
            raise ValueError('Invalid docx file')
        pages=parser(blob,Path(key).suffix.lower())
        parts=[(page,part)for page,text in pages for part in chunking(text)]
        if not parts:
            raise ValueError('No extractable text; scanned PDFs need Textract OCR')
        vectors=[]
        embeddings=embed_text([part for _,part in parts],batch_size=settings().BATCH_SIZE)
        for i,((page,part),embed) in enumerate((zip(parts,embeddings))):
            vectors.append({"id": f"{doc['id']}:{i}",'values':embed,
                            'metadata':{'title':doc['title'],'page': page,'document_id':str(doc['id']),'allowed_groups':doc['allowed_groups'],
                            'chunk_text':part}})
        for i in range(0,len(vectors),50):
            upsert(user=doc['user_id'],vectors=vectors[i:i+50])
        with connection_docs() as conn:
            conn.execute("UPDATE documents SET status='ready' WHERE id=%s",(doc['id'],))
            audit(conn, doc['owner_sub'],doc['user_id'],'ingest_ready',{'document_id':str(doc['id']),'chunks':len(parts)})
            log.info('Ingested document %s chunks=%d', doc['id'], len(parts))
    except Exception:
        log.exception('Ingestion failed for key %s',key)
        with connection_docs() as conn:
            conn.execute("UPDATE documents SET status='failed' WHERE id=%s",(doc['id'],))
        raise





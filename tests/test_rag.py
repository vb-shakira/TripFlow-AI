import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from rag import KnowledgeBase
from rag import knowledge_base as knowledge_module

def test_documents_exist(): assert len(KnowledgeBase().list_documents())>=5
def test_cancellation_retrieval(): assert KnowledgeBase().retrieve("hotel cancellation",2)
def test_budget_retrieval(): assert any("budget" in x["document"] for x in KnowledgeBase().retrieve("trip budget contingency",3))
def test_evidence_schema():
 e=KnowledgeBase().retrieve("baggage policy",1)[0]; assert {"document","page","text"}<=set(e)
def test_document_index_and_delete_lifecycle():
 with TemporaryDirectory(dir=os.environ["TRIPFLOW_LOG_DIR"]) as folder:
  source=Path(folder)/"temporary_policy.txt"
  source.write_text("Trip cancellation requires manager review and documented approval.",encoding="utf-8")
  kb=KnowledgeBase(folder)
  assert kb.list_documents()==["temporary_policy.txt"]
  assert kb.index()["indexed"]==1
  assert kb.retrieve("cancellation manager approval",1)[0]["document"]=="temporary_policy.txt"
  result=kb.delete_document("temporary_policy.txt")
  assert result["deleted"]=="temporary_policy.txt" and kb.list_documents()==[]

def test_supabase_storage_seed_delete_and_cold_start_tombstone(monkeypatch):
 with TemporaryDirectory(dir=os.environ["TRIPFLOW_LOG_DIR"]) as folder:
  path=Path(folder)/"company_policy.txt"
  path.write_text("Permanent policy source",encoding="utf-8")
  metadata={}
  storage={}
  kb=KnowledgeBase(folder)
  config=("https://example.supabase.co","sb_secret_test","tripflow-knowledge")
  monkeypatch.setattr(kb,"_remote_config",lambda:config)
  monkeypatch.setattr(kb,"_remote_document_rows",lambda _url,_key:list(metadata.values()))
  monkeypatch.setattr(kb,"_upload_storage_object",lambda _url,_key,_bucket,name,content,_type:storage.__setitem__(name,content))
  monkeypatch.setattr(kb,"_download_storage_object",lambda _url,_key,_bucket,name:storage[name])
  monkeypatch.setattr(kb,"_upsert_metadata",lambda _url,_key,name,status,content_type,size:metadata.__setitem__(name,{"filename":name,"status":status,"content_type":content_type,"size_bytes":size}))
  monkeypatch.setattr(kb,"_delete_storage_object",lambda _url,_key,_bucket,name:storage.pop(name,None))
  assert kb.list_documents()==["company_policy.txt"]
  assert storage["company_policy.txt"]==b"Permanent policy source"
  chunk_batches=[]
  ok=SimpleNamespace(raise_for_status=lambda:None)
  monkeypatch.setattr(knowledge_module.httpx,"delete",lambda *args,**kwargs:ok)
  monkeypatch.setattr(knowledge_module.httpx,"post",lambda *args,**kwargs:(chunk_batches.append(kwargs.get("json",[])) or ok))
  indexed=kb.index()
  assert indexed["backend"]=="supabase-storage-text"
  assert chunk_batches and chunk_batches[0][0]["document"]=="company_policy.txt"
  monkeypatch.setattr(kb,"index",lambda:{"indexed":0,"backend":"supabase-storage-pgvector","errors":[]})
  assert kb.delete_document("company_policy.txt")["deleted"]=="company_policy.txt"
  assert metadata["company_policy.txt"]["status"]=="deleted"
  assert "company_policy.txt" not in storage and not path.exists()
  # Simulate the original bundled file appearing on a fresh serverless runtime.
  path.write_text("Bundled old copy",encoding="utf-8")
  KnowledgeBase._synchronised_runtimes.clear()
  assert kb.list_documents()==[] and not path.exists()

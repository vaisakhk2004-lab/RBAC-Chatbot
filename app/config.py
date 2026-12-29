from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
    model_config=SettingsConfigDict(env_file='.env',extra='ignore')
    PINECONE_API_KEY :str = ''
    PINECONE_HOST_INDEX :str = 'enterprise - rag'
    PINECONE_REGION :str  = 'us-east-1'
    PINECONE_CLOUD :str  = 'aws'
    PINECONE_TIMEOUT : int= 180
    MIN_SCORE :float = 0.3
    MAX_SCORE :float = 1.0
    BATCH_SIZE : int = 2
    OPEN_ROUTER_API_KEY :str = ''
    AWS_ACCESS_KEY_ID :str = ''
    AWS_SECRET_ACCESS_KEY :str = ''
    AWS_GUARDRAIL_NAME:str  ='guardrail-333'
    AWS_GUARDRAIL_ID:str ='eude0gkp31l0'
    AWS_GUARDRAIL_VERSION :str = "4"
    AWS_LOCATION :str  = 'ap-southeast-2'
    BUCKET_NAME :str  = 'multimodal-rag-bucket-1965'
    MODEL :str  =  'amazon.nova-lite-v1:0'
    EMBEDDING_MODEL :str  = 'global.cohere.embed-v4:0'
    EMBEDDING_DIM : int = 1024
    EMBEDDING_BATCH_SIZE : int = 90
    DATABASE_URL :str = ''
    EMPLOYEE_DATABASE_URL :str = ''
    JWT_SECRET :str = ''
    RIUS_API_KEY :str = ''
    RIUS_SERVICE_NAME :str  = 'RAG project 1965'
    RIUS_DISABLED :bool = False
    RIUS_CAPTURE_CONTENT :bool = False
    MAX_UPLOAD_BYTES : int =10485760
    HITL_ENABLED :bool = True
    MEMORY_TURNS : int = 6
@lru_cache(maxsize=None)
def settings()-> Settings:
    return Settings()


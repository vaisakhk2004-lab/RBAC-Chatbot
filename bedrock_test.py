import boto3, json

client = boto3.client("bedrock-runtime", region_name="ap-southeast-2")

response = client.invoke_model(
    modelId="global.cohere.embed-v4:0",
    body=json.dumps({
        "texts": ["hello world"],
        "input_type": "search_document",
        "embedding_types": ["float"],
    }),
    accept="*/*",
    contentType="application/json",
)

result = json.loads(response["body"].read())
print(result["embeddings"]["float"][0][:5])

response = client.converse(
    modelId="amazon.nova-lite-v1:0",
    messages=[
        {"role": "user", "content": [{"text": "Explain RAG in one sentence."}]}
    ],
    inferenceConfig={"maxTokens": 300, "temperature": 0.3},
)

print(response["output"]["message"]["content"][0]["text"])
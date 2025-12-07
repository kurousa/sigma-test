import os
import glob
import yaml
import requests
import subprocess
import json
import sys

# Kibanaの設定 (環境変数から取得、なければデフォルト値)
# 注意: CIから実行する場合、ホストのKibanaに届くIPを指定する必要があります
KIBANA_URL = os.getenv("KIBANA_URL", "http://localhost:5601")
HEADERS = {
    "kbn-xsrf": "true",  # Kibana APIには必須のヘッダー
    "Content-Type": "application/json"
}

def get_sigma_query(filepath):
    """sigma-cliを使ってファイルをLuceneクエリに変換する"""
    cmd = [
        "sigma", "convert",
        "-t", "lucene",
        "--without-pipeline",
        filepath
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Error converting {filepath}: {result.stderr}")
        sys.exit(1)
    return result.stdout.strip()

def deploy_to_kibana(filepath):
    """YAMLを読み込み、Kibana APIにPOSTする"""
    with open(filepath, 'r') as f:
        sigma_data = yaml.safe_load(f)

    rule_id = sigma_data.get('id')
    title = sigma_data.get('title')
    description = sigma_data.get('description', '')
    
    # Sigmaで生成したクエリを取得
    query_string = get_sigma_query(filepath)
    
    print(f"Deploying: {title} (ID: {rule_id})")
    print(f"Query: {query_string}")

    # Kibana Saved Objectの構造を作成
    # searchSourceJSONは「JSONの中の文字列化されたJSON」である必要があります
    search_source = {
        "query": {
            "query": query_string,
            "language": "lucene"
        },
        "indexRefName": "kibanaSavedObjectMeta.searchSourceJSON.index",
        "filter": []
    }

    payload = {
        "attributes": {
            "title": f"[SIGMA] {title}",  # 識別しやすいよう接頭辞をつける
            "description": description,
            "kibanaSavedObjectMeta": {
                "searchSourceJSON": json.dumps(search_source)
            }
        }
    }

    # API: Saved Objectの作成/更新 (IDを指定して上書き)
    # 既存があれば上書きするために overwrite=true をつける
    url = f"{KIBANA_URL}/api/saved_objects/search/{rule_id}?overwrite=true"
    
    try:
        response = requests.post(url, headers=HEADERS, json=payload)
        response.raise_for_status()
        print(f"SUCCESS: Deployed to Kibana! Response: {response.json().get('id')}\n")
    except requests.exceptions.RequestException as e:
        print(f"FAILED: {e}")
        if e.response is not None:
            print(e.response.text)
        sys.exit(1)

def main():
    # カレントディレクトリのymlファイルを全て処理
    files = glob.glob("rules/*.yml")
    print(f"Found {len(files)} yaml files to process.")
    if not files:
        print("No yaml files found.")
        return

    for filepath in files:
        print(f"Processing file: {filepath}")
        deploy_to_kibana(filepath)

if __name__ == "__main__":
    main()
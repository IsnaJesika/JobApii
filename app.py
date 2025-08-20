from flask import Flask, request, jsonify
import pandas as pd
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import requests

app = Flask(__name__)


@app.route('/rekomendasi', methods=['POST'])
def rekomendasi():
    # 1. Ambil data lowongan dari API Laravel
    # ganti port kalau beda
    response = requests.get('http://localhost:8000/api/jobs')
    jobs = response.json()

    # 2. Konversi ke DataFrame
    df = pd.DataFrame(jobs)

    # 3. Gabungkan teks untuk representasi
    df['text'] = df['title'] + ' ' + \
        df['description'] + ' ' + df.get('category', '')

    # 4. Ambil data user dari Laravel
    data = request.json
    profile_text = (
        data.get('jurusan', '') + ' ' +
        data.get('hard_skill', '') + ' ' +
        data.get('minat', '')
    ).lower()

    texts = df['text'].tolist()
    texts.append(profile_text)

    # 5. Hitung kemiripan
    vectorizer = TfidfVectorizer()
    tfidf_matrix = vectorizer.fit_transform(texts)
    sim_scores = cosine_similarity(
        tfidf_matrix[-1], tfidf_matrix[:-1]).flatten()

    top_indices = np.argsort(sim_scores)[::-1][:5]
    result = df.iloc[top_indices][[
        'title', 'company', 'location', 'category', 'link']]

    return result.to_json(orient='records')


if __name__ == '__main__':
    app.run(port=5000)

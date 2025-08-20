# File: rekomendasi.py

import os
import logging
from contextlib import asynccontextmanager

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# ================================
# SETUP ENV dan LOGGINGFF
# ================================
load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ================================
# VARIABEL GLOBAL
# ================================
global_jobs_data = []
global_vectorizer = TfidfVectorizer()
global_tfidf_matrix = None

# ================================
# LIFESPAN STARTUP
# ================================


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Server startup: Memulai proses inisialisasi model...")
    try:
        fetched_jobs = fetch_jobs_from_laravel()
        global_jobs_data.clear()
        # <- Bersihkan duplikat di awal
        global_jobs_data.extend(remove_duplicates(fetched_jobs))
        update_recommendation_model()
        logger.info("Inisialisasi model selesai.")
    except Exception as e:
        logger.error(f"Gagal melakukan inisialisasi saat startup: {e}")
    yield
    logger.info("Server shutdown.")

# ================================
# INISIALISASI APLIKASI
# ================================
app = FastAPI(
    title="Job Recommendation API",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ================================
# HELPER FUNCTIONS
# ================================


def create_job_text_features(job):
    return " ".join([
        str(job.get("title", "")),
        str(job.get("description", "")),
        str(job.get("requirements", "")),
        str(job.get("category", "")),
        str(job.get("location", "")),
        str(job.get("company", "")),
        str(job.get("work_type", ""))
    ]).lower()


def update_recommendation_model():
    pass  # Tidak diperlukan jika pakai TF-IDF setiap request


def fetch_jobs_from_laravel():
    laravel_url = "http://127.0.0.1:8001/job-list-api"
    try:
        logger.info(f"Mengambil data job dari Laravel API di {laravel_url}...")
        response = requests.get(laravel_url, headers={
                                "Accept": "application/json"}, timeout=15)
        response.raise_for_status()
        jobs_data = response.json()
        if not isinstance(jobs_data, list):
            logger.error(
                f"Data dari Laravel bukan list, melainkan {type(jobs_data)}")
            return []
        logger.info(
            f"Berhasil mengambil {len(jobs_data)} job dari Laravel API")
        return jobs_data
    except Exception as e:
        logger.error(f"Gagal mengambil data dari Laravel API: {str(e)}")
        return []


def remove_duplicates(jobs):
    """Hilangkan duplikat berdasarkan kombinasi title + company"""
    seen = set()
    unique_jobs = []
    for job in jobs:
        key = (job.get("title", "").strip().lower(),
               job.get("company", "").strip().lower())
        if key not in seen:
            seen.add(key)
            unique_jobs.append(job)
    logger.info(f"Total job unik setelah filter: {len(unique_jobs)}")
    return unique_jobs

# ================================
# ENDPOINT: REKOMENDASI
# ================================


@app.post("/recommend")
async def recommend(request: Request):
    try:
        data = await request.json()
        profile_data = data.get("profile_data", {})

        minat = str(profile_data.get("minat", "")).split(",")
        skill = str(profile_data.get("hard_skill", "")).split(",")
        jurusan = str(profile_data.get("jurusan", ""))
        prodi = str(profile_data.get("prodi", ""))

        user_query = " ".join([
            *[m.strip().lower() for m in minat],
            *[s.strip().lower() for s in skill],
            jurusan.lower(),
            prodi.lower()
        ])

        job_texts = [create_job_text_features(job) for job in global_jobs_data]
        all_texts = [user_query] + job_texts

        global global_tfidf_matrix
        global_vectorizer.fit(all_texts)
        tfidf_matrix = global_vectorizer.transform(all_texts)
        global_tfidf_matrix = tfidf_matrix

        similarities = cosine_similarity(
            tfidf_matrix[0:1], tfidf_matrix[1:]).flatten()

        job_scores = []
        for idx, score in enumerate(similarities):
            job = global_jobs_data[idx]
            job_scores.append({
                "id": job.get("id"),
                "title": job.get("title", ""),
                "company": job.get("company", ""),
                "location": job.get("location", ""),
                "score": float(score)
            })

        # Hapus duplikat berdasarkan title + company
        sorted_jobs = sorted(
            job_scores, key=lambda x: x["score"], reverse=True)
        seen = set()
        top_jobs = []
        for job in sorted_jobs:
            key = (job["title"].strip().lower(),
                   job["company"].strip().lower())
            if key not in seen:
                seen.add(key)
                top_jobs.append(job)
            if len(top_jobs) == 15:
                break

        logger.info("Top recommended jobs:")
        for job in top_jobs:
            logger.info(
                f"{job['title']} @ {job['company']} — {job['score']:.4f}")

        return {"recommendations": top_jobs, "total": len(top_jobs)}

    except Exception as e:
        logger.error(f"Error saat rekomendasi: {str(e)}")
        raise HTTPException(
            status_code=500, detail="Gagal menghasilkan rekomendasi")

# ================================
# ENDPOINT: REFRESH JOBS
# ================================


@app.post("/refresh_jobs")
async def refresh_jobs():
    try:
        fetched_jobs = fetch_jobs_from_laravel()
        unique_jobs = remove_duplicates(fetched_jobs)
        global global_jobs_data
        global_jobs_data.clear()
        global_jobs_data.extend(unique_jobs)
        update_recommendation_model()
        return {"success": True, "message": f"Model diperbarui dengan {len(unique_jobs)} job"}
    except Exception as e:
        logger.error(f"Gagal refresh job: {e}")
        raise HTTPException(status_code=500, detail="Gagal update data job")

# ================================
# ENDPOINT: CEK STATUS
# ================================


@app.get("/")
async def root():
    return {
        "message": "Job Recommendation API is running",
        "total_jobs": len(global_jobs_data),
        "model_ready": global_tfidf_matrix is not None
    }

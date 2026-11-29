# SkillMatch – AI-Powered Career Guidance & Learning Platform

[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://share.streamlit.io/)
[![GitHub Repository](https://img.shields.io/badge/GitHub-Repository-blue?logo=github)](https://github.com/gopichand491/mobile-computing-project)
[![Python Version](https://img.shields.io/badge/python-3.9%20%7C%203.10%20%7C%203.11-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**SkillMatch** is a full-stack, AI-powered career guidance and skill development platform built with Python, Streamlit, SQLite, Scikit-learn, and the Google Gemini REST API. It analyzes a student's academic profile, skills, interests, and diagnostic scores to recommend careers, diagnose 3-tier skill gaps, build ATS-scored resumes, run AI mock interviews, surface live job opportunities, answer questions by voice (English & Telugu), predict career readiness trajectories, and export official downloadable PDF reports.

- **GitHub Repository**: [https://github.com/gopichand491/mobile-computing-project](https://github.com/gopichand491/mobile-computing-project)
- **Live Deployment Platform**: Streamlit Community Cloud

---

## 📋 Table of Contents
1. [Project Objectives & New Modules](#1-project-objectives--new-modules)
2. [Problem Statement & Proposed Solution](#2-problem-statement--proposed-solution)
3. [Technology Stack](#3-technology-stack)
4. [Dataset Details & Transparency](#4-dataset-details--transparency)
5. [Machine Learning Algorithm](#5-machine-learning-algorithm)
6. [Core Modules & Architecture](#6-core-modules--architecture)
7. [Application Pages (18 Pages)](#7-application-pages-18-pages)
8. [Live Demonstration Guide](#8-live-demonstration-guide)
9. [Installation & Local Execution](#9-installation--local-execution)
10. [Streamlit Community Cloud Deployment & Secrets Setup](#10-streamlit-community-cloud-deployment--secrets-setup)
11. [Testing & Verification](#11-testing--verification)

---

## 1. Project Objectives & New Modules

### Core Career Intelligence Platform & Futuristic UX
1. **Sequential 8-Step Guided Student Journey (`modules/student_journey.py`)**: Automatic step progression (Registration → Skill Assessment → Learner Profile → Career Recommendations → Skill Gap Analysis → Learning Pathway → Progress Tracking → PDF Career Report), persistent SQLite state (`student_journey_progress`), Previous/Continue navigation, and automatic resume at the last incomplete step.
2. **Futuristic 3D Interface, Custom Cursor & UI Sound Engine (`assets/premium_ui.py`)**: Animated aurora gradient theme, Canvas 3D wireframe polyhedrons & CSS 3D floating geometry with reduced-motion/low-power safeguards, desktop-only custom neon cursor with particle trail and click ripples, plus Web Audio sound effects with ON/OFF toggle, volume control, and automatic Voice Assistant non-interruption.
3. **Interactive Analytics Command Center & Learning Profiles**: Live readiness gauge, competency radar, inline profile/skill editing, and unlockable achievement badges stored in SQLite.
4. **Machine Learning Recommendations & Gap Diagnosis**: Dynamic match percentages using TF-IDF Vectorization and Cosine Similarity against O*NET occupational requirements, 3-tier gap breakdown, and multi-career comparison.
5. **3-Tier Personalized Learning Pathway & Official PDF Career Report**: Beginner/Intermediate/Advanced roadmaps with SQLite completion tracking and downloadable ReportLab PDF dossiers.

### 5 Advanced AI Suite Modules
7. **📄 AI Resume Builder & ATS Analyzer (`pages/14_AI_Resume_Builder.py`)**:
   - Upload PDF resumes and extract Education, Skills, Experience, and Projects via `pypdf` + Gemini AI (with deterministic fallback).
   - Compute ATS compatibility scores (`0–100`), keyword matches/gaps, strengths, and actionable improvement suggestions saved to SQLite.
   - Generate clean, ATS-friendly downloadable PDF resumes across 3 templates: **Modern Tech**, **Executive Classic**, and **Minimalist Creative**.
8. **🎤 AI Mock Interview System (`pages/15_AI_Mock_Interview.py`)**:
   - Conduct **Technical**, **HR / Behavioral**, or **Mixed** interviews customized to student skills and target roles.
   - Evaluate answers per question using Gemini AI (with deterministic keyword/depth fallback) returning scores (`0–10`), strengths, weaknesses, and ideal-answer tips, plus full performance charts and SQLite history.
9. **💼 Live Job Opportunities (`pages/16_Live_Job_Opportunities.py`)**:
   - Fetches real-time public job openings (internships, fresher, remote, full-time, part-time) from verified public APIs: **Remotive**, **Arbeitnow**, and **The Muse**.
   - Transparently computes skill-match percentages, matched/missing skill badges, eligibility labels, and direct application links (**zero fabricated/dummy listings**).
10. **🎙️ AI Voice Assistant (`pages/17_AI_Voice_Assistant.py`)**:
    - Supports **English** and **Telugu (`తెలుగు`)** career Q&A using 16 kHz microphone capture (`st.audio_input`), dual STT (Gemini multimodal + zero-key `SpeechRecognition` `en-IN`/`te-IN`), and browser dictation helpers.
    - Maintains multi-turn conversation context using the student's SQLite profile and speaks responses via `gTTS` MP3 synthesis with Auto-Play, Play/Replay, Stop, and Download controls (plus browser `SpeechSynthesis` fallback).
11. **🔮 AI Career Prediction & Skill Gap Hub (`pages/18_AI_Career_Prediction.py`)**:
    - Combines student education, interests, registered skills, diagnostic scores, learning progress, and Scikit-learn TF-IDF similarity across curated & O*NET roles.
    - Displays top-3 predicted careers, multi-dimensional readiness radar charts, critical missing-skill breakdowns, AI explanations, and 4-stage personalized roadmaps with 1-click sync to **Learning Pathway**.

---

## 2. Problem Statement & Proposed Solution

### Problem Statement
Graduating engineering students frequently lack clarity on which career trajectories align with their true competencies, how their resumes fare in ATS filters, how to practice realistic interviews, and which live openings match their skills.

### Existing System vs. SkillMatch Platform

| Feature | Traditional Portals | SkillMatch Platform |
| :--- | :--- | :--- |
| **Personalization** | Static questionnaires | TF-IDF + Cosine Similarity + Multi-dimensional Career Prediction |
| **Dataset** | Hardcoded / opaque | Standardized U.S. DOL O*NET occupational dataset (53+ careers) |
| **Competency Diagnosis** | Binary yes/no | 3-Tier Diagnosis + Radar Readiness Breakdown |
| **Resume & ATS** | Manual templates only | PDF extraction (`pypdf`), Gemini ATS scoring & 3 PDF templates |
| **Interview Practice** | Static question lists | Interactive Gemini-evaluated Technical/HR mock interviews |
| **Live Openings** | Stale or manual links | Verified live public APIs (Remotive, Arbeitnow, The Muse) matched to profile |
| **Voice Support** | Text-only | English & Telugu voice Q&A + spoken MP3 answers |
| **Persistence** | Session-only | 11-table SQLite database (WAL mode, foreign keys + 8-step journey tracking) |

---

## 3. Technology Stack

- **Programming Language**: Python 3.9+
- **Web Frontend**: Streamlit (`>=1.40.0`, futuristic 3D aurora glassmorphism UI, custom cursor + click ripples, and Web Audio sound controls for desktop & mobile)
- **Cloud Reasoning & Speech**: Google Gemini REST API (`gemini-flash-lite-latest`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-flash-latest` via `X-goog-api-key` header) + Built-in Local AI fallback
- **Voice Recognition & Synthesis**: `SpeechRecognition` (`>=3.10.0`, zero-key `en-IN` / `te-IN` fallback) + Gemini Multimodal STT + `gTTS` (`>=2.5.0`, English & Telugu MP3 synthesis) + Web Speech API helpers
- **Data Processing & ML**: Pandas, NumPy, Scikit-learn (`TfidfVectorizer`, `cosine_similarity`)
- **Data Visualizations**: Plotly Graph Objects & Plotly Express
- **Database**: SQLite3 (WAL mode, foreign key enforcement, connection pooling)
- **PDF Parsing & Generation**: `pypdf` (`>=4.0.0`) & `ReportLab` (`>=4.0.0`)
- **Automated Testing**: Pytest + Streamlit `AppTest`

---

## 4. Dataset Details & Transparency

- **Primary Source**: O*NET Online Occupational Information Network (U.S. Department of Labor / Employment & Training Administration)
- **URL**: https://www.onetcenter.org/database.html
- **License**: Public Domain (U.S. Government Open Data)
- **Processed File**: `data/processed/cleaned_career_skills.csv` (53 curated career profiles spanning 7 domains: Technology & IT, Data Science & Analytics, Business & Management, Healthcare, Engineering, Creative & Design, Education)
- **Live Job APIs**: Public endpoints of [Remotive](https://remotive.com/api/remote-jobs), [Arbeitnow](https://www.arbeitnow.com/api/job-board-api), and [The Muse](https://www.themuse.com/api/public/jobs) (no fake/hardcoded fallback jobs).
- **Custom Dataset Upload**: Supported under Page 11 (`Dataset Information`).

---

## 5. Machine Learning Algorithm

SkillMatch uses **TF-IDF Vectorization combined with Cosine Similarity**:

1. **Term Frequency – Inverse Document Frequency (TF-IDF)**:
   $$\text{TF}(t, d) = \frac{\text{count of term } t \text{ in document } d}{\text{total terms in } d}, \qquad \text{IDF}(t) = \log\left(\frac{1 + N}{1 + \text{df}(t)}\right) + 1$$
2. **Student Vector Projection**: Registered and assessed skills are projected into the fitted occupational TF-IDF vector space.
3. **Cosine Similarity**:
   $$\text{Cosine Similarity}(S, C) = \frac{S \cdot C}{\|S\| \times \|C\|}$$
4. **Multi-Dimensional Career Prediction**: Combines technical skill coverage, skill depth, SQLite assessment scores, learning momentum, education/interest fit, and TF-IDF similarity into a transparent 0–100 readiness index.

---

## 6. Core Modules & Architecture

```
SkillMatch/
├── app.py                              # Entry point, sidebar navigation & Home dashboard
├── requirements.txt                    # Streamlit Cloud & local dependencies
├── README.md                           # Documentation & setup guide
├── .gitignore                          # Protects secrets (.streamlit/secrets.toml, .env, *.db)
│
├── .streamlit/
│   └── config.toml                     # Theme & server configuration
│
├── data/
│   ├── raw/                            # Source datasets
│   ├── processed/cleaned_career_skills.csv
│   └── sample/sample_student_data.csv
│
├── database/
│   ├── db_connection.py                # SQLite connection pool (WAL, FK constraints)
│   └── db_setup.py                     # 10-table schema + demo profile seeding
│
├── ml/
│   ├── data_preprocessing.py           # Dataset cleaning & O*NET loader
│   ├── feature_engineering.py          # TF-IDF SkillFeatureEncoder
│   ├── recommendation_model.py         # Cosine similarity recommender + rationales
│   └── model_evaluation.py             # Diversity & coverage evaluation
│
├── modules/
│   ├── student_registration.py         # Student CRUD & authentication
│   ├── skill_assessment.py             # MCQ grading & competency sync
│   ├── learner_profile.py              # Profile analytics helpers
│   ├── career_recommendation.py        # Recommendation persistence
│   ├── skill_gap_analysis.py           # 3-tier deficit diagnosis
│   ├── learning_pathway.py             # 3-tier curriculum generator & SQLite sync
│   ├── progress_tracking.py            # Topic completion tracking
│   ├── report_generator.py             # Official ReportLab career dossier PDF
│   ├── ai_chatbot.py                   # Gemini REST API (X-goog-api-key) + Local AI fallback
│   ├── resume_engine.py                # PDF extractor, Gemini ATS analyzer & 3 PDF templates
│   ├── mock_interview.py               # Technical/HR interview generator & evaluator
│   ├── job_opportunities.py            # Remotive, Arbeitnow & The Muse live API aggregator
│   ├── voice_assistant.py              # English/Telugu voice Q&A, gTTS & Gemini transcription
│   └── career_prediction.py            # Career prediction radar, gap diagnosis & 4-stage roadmap
│
├── pages/
│   ├── 1_Dashboard.py                  # Analytics Dashboard
│   ├── 2_Registration.py               # Registration, Login & 1-Click Demo
│   ├── 3_Skill_Assessment.py           # Interactive MCQ Quiz & Skill Matrix
│   ├── 4_Learner_Profile.py            # Visual Competency Analytics
│   ├── 5_Career_Recommendations.py     # Top ML Career Recommendations
│   ├── 6_Skill_Gap_Analysis.py         # 3-Tier Gap Diagnosis
│   ├── 7_Career_Comparison.py          # Multi-Career Side-by-Side Comparison
│   ├── 8_Learning_Pathway.py           # 3-Tier Roadmap Checklists
│   ├── 9_Progress_Tracking.py          # Cross-Career Completion Tracking
│   ├── 10_Career_Report.py             # Downloadable Official PDF Report
│   ├── 11_Dataset_Information.py       # O*NET Explorer & CSV Upload
│   ├── 12_About_Project.py             # Architecture & Algorithms
│   ├── 13_AI_Career_Assistant.py       # Full-Screen AI Career Mentor
│   ├── 14_AI_Resume_Builder.py         # Module 1: AI Resume Builder & ATS Analyzer
│   ├── 15_AI_Mock_Interview.py         # Module 2: AI Mock Interview System
│   ├── 16_Live_Job_Opportunities.py    # Module 3: Live Job Opportunities
│   ├── 17_AI_Voice_Assistant.py        # Module 4: AI Voice Assistant (English & Telugu)
│   └── 18_AI_Career_Prediction.py      # Module 5: Career Prediction & Skill Gap Hub
│
├── tools/
│   ├── validate_gemini_key.py          # Diagnostic tool for verifying Gemini API keys
│
├── assets/mic_component/               # Bi-directional hardware microphone selector & live VU recorder
└── tests/                              # 11 automated pytest suites (147 tests) + verify_features.py
```

---

## 7. Application Pages (18 Pages)

| Page | Purpose |
| :--- | :--- |
| **`app.py` / `1_Dashboard.py`** | Home hub & Analytics Dashboard with live SQLite metrics and readiness index |
| **`2_Registration.py`** | Student signup, email login, and 1-click Demo Profile (`Arjun Sharma`) |
| **`3_Skill_Assessment.py`** | Interactive diagnostic MCQ quiz & proficiency ratings |
| **`4_Learner_Profile.py`** | Radar, bar, and pie visualizations of tracked competencies |
| **`5_Career_Recommendations.py`** | Top O*NET TF-IDF career matches with skill gap breakdowns |
| **`6_Skill_Gap_Analysis.py`** | Competent, Low-Proficiency, and Missing skill tiers |
| **`7_Career_Comparison.py`** | Side-by-side comparison of target careers |
| **`8_Learning_Pathway.py`** | Beginner / Intermediate / Advanced roadmaps with verified links |
| **`9_Progress_Tracking.py`** | Topic completion accounting persisted in SQLite |
| **`10_Career_Report.py`** | Exportable official PDF career dossier |
| **`11_Dataset_Information.py`** | O*NET dataset explorer & custom CSV upload |
| **`12_About_Project.py`** | System design & mathematical formulation overview |
| **`13_AI_Career_Assistant.py`** | Context-aware Gemini / Built-in Local AI career chat |
| **`14_AI_Resume_Builder.py`** | PDF resume parser, ATS scorer, and 3-template PDF generator |
| **`15_AI_Mock_Interview.py`** | Role-based Technical/HR mock interviews with AI evaluation & history |
| **`16_Live_Job_Opportunities.py`** | Live jobs & internships from Remotive, Arbeitnow, and The Muse |
| **`17_AI_Voice_Assistant.py`** | Bilingual (English & Telugu) voice/text career Q&A with spoken audio |
| **`18_AI_Career_Prediction.py`** | Career predictions, readiness radar charts & 4-stage roadmap sync |

---

## 8. Live Demonstration Guide

1. Start the app (`streamlit run app.py`) and click **"⚡ Load Demo Profile (Arjun Sharma)"** in the sidebar.
2. Explore core pages (**Skill Assessment**, **Career Recommendations**, **Skill Gap Analysis**, **Learning Pathway**, **Career Report PDF**).
3. Showcase the **Advanced AI Career Suite**:
   - **AI Resume Builder & ATS**: Upload a resume PDF for ATS scoring, or fill/customize details and download a **Modern Tech / Executive Classic / Minimalist Creative** PDF.
   - **AI Mock Interview**: Start a Mixed Technical + HR interview for `Data Scientist`, submit an answer, inspect per-question AI feedback & final score chart.
   - **Live Job Opportunities**: Filter real listings by keyword, job type (`Internship / Fresher`, `Remote`, `Full-time`), and minimum skill match %.
   - **AI Voice Assistant**: Switch between **English** and **Telugu (`తెలుగు`)**, ask by mic or text, and listen to spoken responses.
   - **Career Prediction Hub**: Predict top-3 roles, inspect the 4-dimension readiness radar chart, generate a 4-stage roadmap, and click **Save to Learning Pathway**.

---

## 9. Installation & Local Execution

```bash
# 1. Clone the repository
git clone https://github.com/gopichand491/mobile-computing-project.git
cd mobile-computing-project

# 2. Install dependencies
pip install -r requirements.txt

# 3. (Optional) Configure local Gemini API key for live cloud AI
# Create .streamlit/secrets.toml (gitignored):
# GEMINI_API_KEY = "AIzaSy..."

# 4. Run the Streamlit app
streamlit run app.py
```

Open `http://localhost:8501` in your browser. Without a Gemini API key, all modules operate seamlessly using SkillMatch's Built-in Local AI & deterministic engines.

---

## 10. Streamlit Community Cloud Deployment & Secrets Setup

1. Go to [share.streamlit.io](https://share.streamlit.io/) and click **"New app"**.
2. Configure deployment settings:
   - **Repository:** `gopichand491/mobile-computing-project`
   - **Branch:** `main`
   - **Main file path:** `app.py`
3. Add your Gemini API key securely (**never** commit secrets to Git):
   - Open your deployed app's **Settings (`⋮` or Manage app) → Secrets**.
   - Paste:
     ```toml
     GEMINI_API_KEY = "YOUR_GOOGLE_AI_STUDIO_GEMINI_API_KEY"
     ```
   - Click **Save** and reboot/rerun the app if prompted.
4. `SkillMatch` automatically reads `st.secrets["GEMINI_API_KEY"]` across the AI Career Assistant, Resume Analyzer, Mock Interviewer, Voice Assistant, and Career Prediction Hub, while `.gitignore` excludes `.streamlit/secrets.toml`, `.env`, and `*.db`.

---

## 11. Testing & Verification

Run the complete test suite and end-to-end feature verifier:

```bash
python -m pytest tests/ -v
python tests/verify_features.py
```

### Automated Test Suites (147 tests across 11 files)
- `tests/test_ai_chatbot.py` (16 tests): Credential lookup, non-destructive `secrets.toml` persistence, key redaction, connection test & 404 model discovery, context building, streaming, Local AI intents, API error fallback
- `tests/test_career_prediction.py` (30 tests): Readiness dimensions, 1–5 & 0–100 score normalization, O*NET integration, 4-stage roadmaps, Learning Pathway sync
- `tests/test_database.py` (6 tests): Student CRUD, validation, email login, skill persistence
- `tests/test_job_opportunities.py` (27 tests): Text/skill matching, job type inference, eligibility labels, cache clearing, mocked API filters, zero-fabrication guarantee
- `tests/test_mock_interview.py` (9 tests): Technical/HR/Mixed question generation, answer evaluation, Gemini mocks, SQLite history persistence
- `tests/test_preprocessing.py` (11 tests): Dataset integrity, O*NET schema, skill normalization, TF-IDF encoder
- `tests/test_recommendation.py` (9 tests): Cosine similarity ranking, gap detection, filters, diversity metrics
- `tests/test_resume_engine.py` (5 tests): All 3 ReportLab PDF templates, `pypdf` round-trip extraction, ATS scoring, Gemini mock, SQLite history
- `tests/test_student_journey.py` (4 tests): Sequential 8-step ordering, neighbors, SQLite reconciliation & resume-incomplete-step, achievements
- `tests/test_voice_assistant.py` (23 tests): English/Telugu STT/TTS, audio telemetry, Windows virtual-mic detection, PCM16 WAV normalization, SpeechRecognition fallback, multi-turn history, Gemini Telugu mock, Telugu Local AI, SQLite history
- `tests/test_workflow_and_report.py` (7 tests): Quiz grading sync, 3-tier roadmaps, progress tracking, ReportLab PDF export

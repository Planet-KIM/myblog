# app/cv_content.py
"""Content of the About/CV page, in Korean and English.

This is the version the blog router imports (``app.routers.blog.router``).

Plain data only (no functions): ``cv_profile`` (name, contacts, Korean/English
role and intro), ``education``, ``experience`` (lab position; bullets may use
inline Markdown such as ``**bold**``), ``industry`` (jobs per language),
``skill_palette`` (skill kind -> chip background colour), ``skills`` (chips
grouped by area, each with a ``kind`` key into ``skill_palette`` and, for a
Korean ``label``, a ``label_en`` shown on the English page) and
``projects`` (list of dicts with ``start_year``/``end_year`` for sorting and
``*_ko``/``*_en`` text), plus ``research_interest`` (the toggled
"Research Interest" section: a title and subtitled bullet groups) and
``cv_posts`` (whose posts with which tag are listed beside the CV).

A project link is ``{"label", "url"}``. A service that only runs inside the
lab network has ``"internal": True`` instead of a ``url``: the page shows its
name with a note and never its address.
"""

# Posts listed beside the CV: this account's public posts carrying this tag.
cv_posts = {"handle": "kdw59520", "tag": "논문리뷰"}

# -----------------------
# 기본 프로필/경력/학력
# -----------------------

cv_profile = {
    "name_ko": "김도원",
    "name_en": "DOWON KIM",
    "email": "kdw59520@gmail.com",
    "github": "https://github.com/Planet-KIM",
    # "website": "https://your-portfolio-example.com",
    "role_ko": "KAIST 의과학대학원(GSMSE) jklab 연구원 · 유전체 서열 모델과 연구 업무의 AI 전환(AX)",
    "role_en": "Researcher, KAIST GSMSE jklab · Genomic Sequence Models & AI Transformation (AX) of Research Workflows",
    "intro_ko": (
        "유전체 서열을 입력으로 받는 딥러닝 모델을 재현·분석하고, 이를 연구자가 매일 쓰는 시스템으로 만들어 왔습니다. "
        "SpliceAI, LaBranchoR, Optimus 5′UTR를 PyTorch로 재구현하고 SpliceAI의 구조를 분석해 대체 구조를 실험했으며, "
        "이 모델들을 하나의 변이 해석 플랫폼(Genomic DataPortal)으로 통합해 3년간 연구실에서 운영하고 있습니다."
    ),
    "intro_en": (
        "I reproduce and analyze deep learning models that take genomic sequence as input, and turn them into systems researchers use every day. "
        "I re-implemented SpliceAI, LaBranchoR and Optimus 5′UTR in PyTorch, analyzed SpliceAI's architecture and experimented with alternatives, "
        "and integrated these models into one variant-interpretation platform (Genomic DataPortal) that I have run in the lab for three years."
    ),
}

education = {
    "ko": {
        "title": "한밭대학교 정보통신공학과 (학사)",
        "period": "졸업 2021.02",
        "desc": (
            "정보기술대학 정보통신공학과에서 "
            "알고리즘, 네트워크, 신호처리, 머신러닝·딥러닝, 데이터 분석 과목을 이수하며 "
            "전산 이론과 구현 역량을 함께 쌓았습니다."
        ),
        # SCSC-C 프로그램
        "extra": (
            "삼성 Convergence S/W Course for College(SCSC-C)을 통해 "
            "운영체제, 데이터베이스, 자료구조, 소프트웨어 개발 입문 등 핵심 CS 과목을 이수했습니다."
        ),
    },
    "en": {
        "title": "B.S. in Information & Communication Engineering, Hanbat University",
        "period": "Graduated Feb 2021",
        "desc": (
            "Completed coursework in algorithms, computer networks, signal processing, "
            "machine learning, deep learning, and data analysis."
        ),
        "extra": (
            "Completed Samsung Convergence S/W Course for College (SCSC-C): "
            "Operating Systems, Databases, Data Structures, and Intro to Software Development."
        ),
    },
}

experience = {
    "ko": {
        "position": "연구원, KAIST 의과학대학원(GSMSE) jklab (유전체 분석 연구실)",
        "period": "2022.05 – 현재",
        "bullets": [
            "대규모 유전체 데이터를 다루는 jklab에서 **전산 시스템 아키텍처 및 AI 모델 구현 파트**를 담당하며 Genomic DataPortal 및 분석 pipeline을 설계·개발.",
            "이질적인 아키텍처를 가진 다중 AI 모델(SpliceAI, MaxEntScan 등)의 구조를 분석하고, "
            "PyTorch 기반의 고성능 추론 엔진으로 재구현 및 모듈화하여 연구 재현성을 획기적으로 향상.",
            "모델 구조 개선 실험과 평가 pipeline을 구축해 변이 해석 연구의 재현성과 생산성을 향상.",
        ],
    },
    "en": {
        "position": "Researcher, jklab (Genomic Analysis Lab), GSMSE, KAIST",
        "period": "May 2022 – Present",
        "bullets": [
            "Lead the **Computational Systems Architecture and AI Implementation** track in jklab, designing and developing the Genomic DataPortal and analysis pipelines for large-scale genomic data.",
            "Analyzed the architecture of heterogeneous AI models (SpliceAI, MaxEntScan, etc.) and "
            "re-implemented them as high-performance PyTorch-based inference engines, enhancing research reproducibility.",
            "Build architecture-experiment and evaluation pipelines to improve the reproducibility and productivity of "
            "variant-interpretation studies.",
        ],
    },
}

# -----------------------
# 산업 경력 (Industry Experience)
# -----------------------

industry = {
    "ko": [
        {
            "company": "㈜몰팩바이오",
            "role": "연구원",
            "period": "2021.02 – 2022.03",
            "desc": "의료 진단용 데이터 분석 및 연구개발 업무 수행, Python 기반 데이터 처리·모델링 경험.",
        },
        {
            "company": "㈜사라 기술연구소",
            "role": "연구원",
            "period": "2020.09 – 2021.01",
            "desc": "C/Java/Python 응용 프로그램 및 웹 서비스 개발, MySQL 기반 데이터베이스 설계·구현.",
        },
    ],
    "en": [
        {
            "company": "MolpaxBio Co., Ltd.",
            "role": "Research Engineer",
            "period": "Feb 2021 – Mar 2022",
            "desc": "Data analysis and R&D for medical diagnostics, including Python-based data processing and modeling.",
        },
        {
            "company": "SARA Tech Lab",
            "role": "Research Engineer",
            "period": "Sep 2020 – Jan 2021",
            "desc": "Developed C/Java/Python applications and web services, and designed MySQL-based databases.",
        },
    ],
}

# -----------------------
# Skill 색 팔레트 + 항목
# -----------------------

skill_palette = {
    "ai": "#e7f5ff",       # 파란계열: AI / 모델링
    "bioai": "#fff0f6",    # 핑크: BioAI 도구들 (도메인 언급 최소화)
    "python": "#fff3bf",   # 노랑: Python 기반 프레임워크/최적화
    "stats": "#e6fcf5",    # 민트: 통계/평가
    "data": "#e3fafc",     # 청록: 데이터/전처리
    "infra": "#f8f0fc",    # 보라: 인프라/엔지니어링
    "default": "#f1f3f5",  # 기본
}

skills = {
    "ml": [
        {"label": "PyTorch", "kind": "python"},
        {"label": "TensorFlow", "kind": "python"},
        {"label": "Transformer", "kind": "ai"},
        {"label": "CNN", "kind": "ai"},
        {"label": "Dilated Conv", "kind": "ai"},
        {"label": "ResNet", "kind": "ai"},
        {"label": "Sequence Modeling", "kind": "ai"},
        {"label": "Algorithm design & model optimization", "kind": "ai"},
    ],
    "bioai": [
        {"label": "SpliceAI", "kind": "bioai"},
        {"label": "MaxEntScan", "kind": "bioai"},
        {"label": "LaBranchoR", "kind": "bioai"},
        {"label": "Optimus 5′UTR", "kind": "bioai"},
        {"label": "VEP", "kind": "bioai"},
    ],
    "se": [
        {"label": "Python 최적화", "label_en": "Python optimization", "kind": "python"},
        {"label": "모듈화 · 리팩토링", "label_en": "Modularization · Refactoring", "kind": "infra"},
        {"label": "대규모 코드베이스 재설계", "label_en": "Large codebase redesign", "kind": "infra"},
        {"label": "API 설계/구현", "label_en": "API design & implementation", "kind": "infra"},
        {"label": "Pipeline 구축", "label_en": "Pipeline development", "kind": "ai"},
        {"label": "GPU 최적화", "label_en": "GPU optimization", "kind": "infra"},
        {"label": "병렬 처리", "label_en": "Parallel processing", "kind": "infra"},
        {"label": "Production 배포", "label_en": "Production deployment", "kind": "infra"},
    ],
    "data": [
        {"label": "Large-Scale Sequence Data", "kind": "data"},
        {"label": "Variant datasets", "kind": "data"},
        {"label": "대규모 전처리", "label_en": "Large-scale preprocessing", "kind": "data"},
        {"label": "모델 평가 자동화", "label_en": "Automated model evaluation", "kind": "stats"},
        {"label": "통계적 분석", "label_en": "Statistical analysis", "kind": "stats"},
        {"label": "Computational genomics & sequence analysis", "kind": "data"},
    ],
}

# -----------------------
# Projects (기간 정렬용 start/end)
# -----------------------

projects = [
    {
        "id": "offtarget_conservation",
        "start_year": 2024,
        "end_year": None,
        "title_ko": "Cross-species Off-target Conservation 분석 도구 개발",
        "title_en": "Cross-species Off-target Conservation Analysis Tool",
        "meta_ko": "CRISPR/ASO 설계 · 종 간 서열 보존도 기반 off-target 위험도 정량화 · 웹 서비스화",
        "meta_en": "CRISPR/ASO design · Cross-species conservation-based off-target risk scoring · Web deployment",
        "bullets_ko": [
            "실험실 요청을 기반으로 인간–마우스–래빗 등 주요 모델동물 간 서열 보존도를 비교하여 off-target 위험을 정량화하는 도구를 직접 제안·설계·구현.",
            "multi-species alignment, edit distance, wobble-aware mismatch 모델을 결합하여 종별 보존도와 off-target 위험도를 계산하는 알고리즘 개발.",
            "ASO-design 결과 파일을 입력으로 받아 각 후보 ASO의 cross-species conservation 지표를 자동 계산하고 CSV로 반환하는 pipeline 구축.",
            "해당 알고리즘을 모듈화(ASOPIPE)하고 웹 UI(ASOVIEW)를 제작하여 연구실 내에서 실제 서비스로 운영, 전임상 실험 설계 지원.",
        ],
        "bullets_en": [
            "Designed and implemented a cross-species off-target analysis tool quantifying sequence conservation among human, mouse, rabbit, and other model organisms.",
            "Developed algorithms integrating multi-species alignment, edit-distance scoring, and wobble-aware mismatch modeling to jointly assess conservation and off-target risks.",
            "Integrated the tool with the aso-design pipeline to automatically compute conservation metrics for each ASO candidate and export structured CSV outputs.",
            "Modularized the analysis pipeline (ASOPIPE) and built a web UI (ASOVIEW), deployed as a real internal service used by the research lab for preclinical decision-making.",
        ],
        "links": [
            {"label": "GitHub: ASOPIPE (module)", "url": "https://github.com/Planet-KIM/ASOPIPE"},
            {"label": "GitHub: ASOVIEW (web UI)", "url": "https://github.com/Planet-KIM/asoview"},
            {"label": "Live Service", "internal": True},
        ],
    },
    {
        "id": "aso",
        "start_year": 2023,
        "end_year": None,
        "title_ko": "ASO Amenability 분석 플랫폼 개발 · Multi-Model Ensemble System",
        "title_en": "ASO Amenability Analysis Platform · Multi-Model Ensemble System",
        "meta_ko": "Nature 2023 관련 Multi-model integration · Variant interpretation 시스템 · Genomic DataPortal",
        "meta_en": "Nature 2023 related Multi-model integration · Variant interpretation system · Genomic DataPortal backend",
        "bullets_ko": [
            "SpliceAI, MaxEntScan, LaBranchoR, VEP, Optimus 5′UTR 등 이질적인 모델들을 재현·최적화하고 공통 Python 모듈로 통합.",
            "연구팀의 생물학적 분류 체계(Taxonomy)를 **Rule-based Decision Layer로 추상화**하고, 다중 AI 모델의 score를 결합해 최종 임상 등급을 결정하는 **앙상블 추론 알고리즘**을 구현·자동화.",
            "Genomic DataPortal에 배포하여 브라우저 기반 변이 탐색 도구로 제공.",
            "연구실의 **Nature(2023) 논문** 연구에 참여연구원으로 참여(저자 아님)하여, 논문의 ASO Amenability 분석 pipeline을 **Python 모듈과 웹 서비스로 구현**.",
        ],
        "bullets_en": [
            "Reproduced and optimized heterogeneous models (SpliceAI, MaxEntScan, LaBranchoR, VEP, Optimus 5′UTR) and integrated them into a shared Python module.",
            "**Abstracted the team's biological taxonomy into a Rule-based Decision Layer** and implemented an **Ensemble Inference Algorithm** that combines scores from multiple models for final clinical classification.",
            "Deployed the pipeline to the lab’s Genomic DataPortal for browser-based variant exploration.",
            "Took part in the lab's **Nature (2023) study** as a participating researcher (not an author), implementing the paper's ASO amenability analysis pipeline **as a Python module and a web service**.",
        ],
        "links": [
            {
                "label": "DataPortal (ASO Amenability)",
                "internal": True,
            },
            {
                "label": "GitHub: jklabkaist/third_party",
                "url": "https://github.com/jklabkaist/third_party",
            },
        ],
    },
    {
        "id": "optimus5utr",
        "start_year": 2023,
        "end_year": 2024,
        "title_ko": "Optimus 5′UTR 모델 재현 및 확장",
        "title_en": "Optimus 5′UTR Reproduction and Extension",
        "meta_ko": "Nature Communications 기반 모델 재현 · 신규 sequence model 개발",
        "meta_en": "Nature Communications-based model reproduction · New sequence models",
        "bullets_ko": [
            "Optimus 5′UTR 논문과 공식 구현을 분석하여 모델 전체를 재현하고, 연구실 환경에 맞는 reproducible workflow 구성.",
            "레거시 코드 의존성을 제거하고 Python/PyTorch 기반으로 현대화하여 실험을 쉽게 재현·확장할 수 있게 설계.",
            "5′UTR 변이 영향 분석을 위해 신규 sequence model 모듈(jkutr5/extensions)을 설계·구현하여 현재 jklab pipeline에서 사용.",
        ],
        "bullets_en": [
            "Analyzed the Optimus 5′UTR paper and reference implementation and fully reproduced the model with a reproducible workflow.",
            "Modernized the codebase by removing legacy dependencies and re-implementing it in Python/PyTorch.",
            "Developed new sequence model modules (jkutr5/extensions) for 5′UTR variant effect analysis, now used in jklab’s pipelines.",
        ],
        "links": [
            {
                "label": "GitHub: jklabkaist/jkutr5",
                "url": "https://github.com/jklabkaist/jkutr5",
            },
        ],
    },
    {
        "id": "spliceai",
        "start_year": 2022,
        "end_year": 2025,
        "title_ko": "SpliceAI 재현 및 모델 구조 개선 실험",
        "title_en": "SpliceAI Reproduction and Architecture Experiments",
        "meta_ko": "TensorFlow 1.x → TF 2.x & PyTorch 이중 재구현 · Dilated Conv 한계 분석 · DataPortal 배포",
        "meta_en": "TensorFlow 1.x → TF 2.x & PyTorch Dual Re-implementation · Dilated Conv limitations · DataPortal deployment",
        "bullets_ko": [
            "[모델 아키텍처 분석 및 개선 연구] SpliceAI 구현을 분석·재현하고, Dilated convolution 구조에서 발생하는 정보 손실을 분석하여 **ResNet Block 추가, Transformer 기반 대체 구조 등 다양한 개선 실험**을 주도적으로 수행.",
            "SpliceAI 논문 구현을 분석·재현하고, **레거시 TensorFlow 1.x 코드베이스**를 **TensorFlow 2.x와 PyTorch 환경** 모두에서 **훈련 및 예측 모듈**로 재구현하여 재현성 및 유연성 확보.",
            "최적화된 모델을 Genomic DataPortal에 배포하여 변이별 splice 영향 예측을 웹 인터페이스로 제공.",
        ],
        "bullets_en": [
            "[Model Architecture Analysis and Improvement Study] Analyzed the original SpliceAI implementation and investigated information loss in dilated convolutions. Conducted various improvement experiments, including **ResNet blocks and Transformer-based alternatives**, to address structural limitations.",
            "Reproduced the original SpliceAI implementation and re-implemented the entire **legacy TensorFlow 1.x codebase** into **both TensorFlow 2.x and PyTorch** environments (including training and prediction modules) for maximum reproducibility and flexibility.",
            "Deployed the optimized model to the Genomic DataPortal to provide web-based splice-effect predictions for variants.",
        ],
        "links": [
            {
                "label": "DataPortal (SpliceAI)",
                "internal": True,
            },
            {
                "label": "GitHub: jkspliceai",
                "url": "https://github.com/jklabkaist/jkspliceai",
            },
        ],
    },
    {
        "id": "labranchor",
        "start_year": 2022,
        "end_year": 2023,
        "title_ko": "LaBranchoR Python 재구현 및 최적화",
        "title_en": "LaBranchoR Python Re-implementation and Optimization",
        "meta_ko": "Legacy 스크립트 → Modern PyTorch · RNA branchpoint 분석",
        "meta_en": "Legacy scripts → Modern PyTorch · RNA branchpoint analysis",
        "bullets_ko": [
            "오래된 스크립트 기반 LaBranchoR 구현을 분석하여 Python/PyTorch로 완전 재구현하고 전처리–embedding–training pipeline 재설계.",
            "입출력 및 구조를 정리해 다른 모델들과 함께 사용할 수 있는 공통 interface로 정리, 속도와 재현성 향상.",
            "현재 jklab의 RNA branchpoint 분석 pipeline에서 실제 사용 중.",
        ],
        "bullets_en": [
            "Analyzed the legacy script-based LaBranchoR implementation and fully re-implemented it in Python/PyTorch.",
            "Refactored I/O and abstractions to provide a clean interface compatible with other models, improving speed and reproducibility.",
            "The resulting model is used in jklab’s RNA branchpoint analysis pipeline.",
        ],
        "links": [
            {
                "label": "GitHub: Planet-KIM/LaBranchoR",
                "url": "https://github.com/Planet-KIM/LaBranchoR",
            },
        ],
    },
    {
        "id": "maxentscan",
        "start_year": 2022,
        "end_year": 2022,
        "title_ko": "MaxEntScan Legacy 코드 현대화(Perl/C → Python) 및 모듈형 분석 시스템 통합",
        "title_en": "MaxEntScan Legacy Code Modernization (Perl/C → Python) and Modular Analysis System Integration",
        "meta_ko": "Perl/C 레거시 코드 → Modern Python (3.8+) 재설계 · 표준화된 분석 모듈 인터페이스 구축",
        "meta_en": "Perl/C Legacy Code → Modern Python (3.8+) Re-design · Standardized Analysis Module Interface",
        "bullets_ko": [
            "Perl/C 기반의 **MaxEntScan 레거시 코드**를 분석하여 **Python 3.8+ 환경**에 맞게 완전히 재설계하고, 재현성 높은 벤치마크와 테스트 구성.",
            "Feature Scoring 로직을 분석 및 개선하고, 기존 분석 pipeline과 함께 사용 가능한 **표준화된 분석 모듈 인터페이스** 형태로 시스템화.",
            "ASO Amenability·SpliceAI 기반 multi-model pipeline의 핵심 모듈로 사용되며 jklab Genomic DataPortal에서도 활용.",
        ],
        "bullets_en": [
            "Analyzed the **MaxEntScan legacy code** based on Perl/C and fully re-designed it for **Modern Python 3.8+** environment, establishing reproducible benchmarks and tests.",
            "Analyzed and improved the Feature Scoring Logic, then standardized the I/O to integrate it into a **Standardized Analysis Module Interface** for broader pipeline compatibility.",
            "Now serves as a core component in multi-model pipelines for ASO Amenability and SpliceAI-based analyses, and in jklab’s Genomic DataPortal.",
        ],
        "links": [
            {
                "label": "GitHub: Planet-KIM/MaxEntScan",
                "url": "https://github.com/Planet-KIM/MaxEntScan",
            },
        ],
    },
    {
        "id": "dataportal",
        "start_year": 2022,
        "end_year": None,
        "title_ko": "Genomic DataPortal: AI·DB 통합 Variant Interpretation 플랫폼",
        "title_en": "Genomic DataPortal: AI & DB-integrated Variant Interpretation Platform",
        "meta_ko": "Varsome 유사 웹 플랫폼 · AI 모델 + VEP/gnomAD/TOPMed 통합 · Variant 분석 시스템",
        "meta_en": "Varsome-like web platform · AI models + VEP/gnomAD/TOPMed integration · Variant analysis system",
        "bullets_ko": [
            "변이를 입력하면 SpliceAI, LaBranchoR, MaxEntScan, Optimus5′UTR, ASO pipeline 등 여러 AI 모델의 예측과 "
            "VEP, gnomAD, TOPMed와 같은 외부 데이터베이스 annotation을 통합해 보여주는 Varsome 유사 variant interpretation 플랫폼을 설계·구현.",
            "모델 inference orchestration, feature aggregation, score normalization을 통합한 variant-centric backend 엔진을 설계하고, "
            "REST API 기반 서버와 웹 시각화 UI를 포함한 full-stack 시스템을 구축.",
            "연구실 서버에서 production 서비스로 운영하여, 연구자들이 일상적으로 변이 해석 및 ASO 분석에 활용하도록 지원.",
        ],
        "bullets_en": [
            "Developed an AI-based variant interpretation platform similar to Varsome, integrating predictions from multiple ML models "
            "(SpliceAI, LaBranchoR, MaxEntScan, Optimus5′UTR, ASO pipeline) with external genomic databases such as VEP, gnomAD, and TOPMed.",
            "Designed a variant-centric backend engine that combines model orchestration, feature aggregation, and score normalization, "
            "and implemented a full-stack system including REST APIs and a web-based visualization UI.",
            "Deployed the system as a production service on the lab’s server, enabling researchers to routinely perform variant interpretation and ASO-related analysis.",
        ],
        "links": [
            {
                "label": "Genomic DataPortal (Variant analysis)",
                "internal": True,
            },
            {
                "label": "GitHub: jkportal",
                "url": "https://github.com/Planet-KIM/jkportal",
            },
        ],
    },
    {
    "id": "computational_bio_teaching",
    "start_year": 2023,
    "end_year": None,
    "title_ko": "KAIST GSMSE jklab 연구실 조교 활동 기반 바이오 데이터 분석 실습 과제 및 자동 평가 시스템 개발",
    "title_en": "Computational Bio-data Analysis Assignments & Automated Evaluation System (Teaching Assistantship at KAIST GSMSE jklab)",
    "meta_ko": "KAIST GSMSE jklab 조교 활동 · MSE703 (Introductory Programming for Biologists) · 계산 실험 기반 교육 · Google Colab 재현 환경 · Python 자동 채점 시스템",
    "meta_en": "Teaching assistantship at KAIST GSMSE jklab · MSE703 (Introductory Programming for Biologists) · Computational experiment-based education · Reproducible Google Colab environment · Python automated grading system",
    "bullets_ko": [
        "KAIST 의과학대학원(GSMSE) jklab 연구실의 MSE703 (Introductory Programming for Biologists) 과목 조교로 활동하며, 바이오 데이터 처리 및 분석 방법을 전산 실습 문제로 설계.",
        "Google Colab 기반 실습 노트북을 구축하여 환경 의존성 없이 재현 가능한 데이터 분석 실습 워크플로우를 제공.",
        "Python 기반 자동 채점 프로그램을 구현하여 다양한 학생 제출 결과에 대해 정확성, 예외 케이스를 체계적으로 검증.",
        "분석 방법을 실행·재현·평가 가능한 계산 절차로 정식화하고, 이를 약 3년간 지속적으로 개선·운영."
    ],
    "bullets_en": [
        "Served as a teaching assistant for MSE703 (Introductory Programming for Biologists) at the KAIST Graduate School of Medical Science and Engineering (GSMSE) jklab, designing computational assignments for bio-data processing and analysis.",
        "Developed Google Colab-based notebooks to provide reproducible, environment-independent data analysis workflows.",
        "Implemented Python-based automated grading programs to systematically evaluate correctness and handle edge cases across diverse student submissions.",
        "Formalized data analysis methods into executable, reproducible, and evaluable computational procedures, and continuously refined and operated them over approximately three years."
    ],
        "links": [
            {
                "label": "Grade Portal",
                "internal": True,
            },
        ],
}

]

# ==========================
#  📌 Research Interest (버튼으로 토글되는 섹션)
# ==========================

research_interest = {
    "title": "RESEARCH INTEREST (연구 관심사)",
    "sections": [
        {
            "subtitle": "1. Genomic Sequence Modeling (유전체 서열 모델)",
            "bullets": [
                "DNA·RNA 서열만으로 스플라이싱, 번역 효율 같은 분자 수준의 결과를 예측하는 sequence model을 연구하고자 합니다.",
                "jklab에서 SpliceAI, LaBranchoR, Optimus 5′UTR를 재현·재구현하고 SpliceAI 2, AlphaGenome을 다루면서 갖게 된 관심",
                "서열에서 변이의 영향을 예측하는 모델의 설계와 학습",
            ],
        },
        {
            "subtitle": "2. Long-range Context & Architecture (긴 문맥과 모델 구조)",
            "bullets": [
                "서열 모델이 먼 거리의 신호를 얼마나, 어떤 구조로 읽어야 하는지에 관심이 있습니다.",
                "Dilated convolution, residual 구조, attention이 긴 서열 문맥을 다루는 방식의 비교",
                "SpliceAI의 dilated convolution 구조를 분석하고 대체 구조를 실험한 경험에서 출발",
            ],
        },
        {
            "subtitle": "3. Reproducibility & Evaluation (재현성과 평가)",
            "bullets": [
                "서로 다른 서열 모델을 같은 데이터와 지표로 다시 돌려 공정하게 비교하는 방법에 관심이 있습니다.",
                "논문 모델의 재현과 재구현을 통한 주장 검증",
                "변이 효과 예측 모델의 평가 방법",
            ],
        },
        {
            "subtitle": "4. AI Transformation of Research Workflows (연구 업무의 AI 전환, AX)",
            "bullets": [
                "연구된 모델이 실제 업무에서 쓰이도록 만드는 일에 관심이 있습니다.",
                "여러 예측 모델을 하나의 추론 시스템과 API로 묶어 연구자가 매일 쓰는 도구로 제공",
                "Genomic DataPortal을 설계·운영하며 연구실의 변이 해석 업무를 모델 기반으로 바꾼 경험에서 출발",
            ],
        },
    ],
}

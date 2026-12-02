# 영상 봇 (쇼츠 제작 + YouTube 업로드)

상품 정보(`products.json`) → 대본(Claude) → 음성(edge-tts) → 세로 영상(ffmpeg) → YouTube 업로드.
제휴 수수료 문구는 영상 하단과 설명란에 자동 삽입됩니다. 업로드한 상품은 `state.json`에 기록되어 중복 제작하지 않습니다.

## 준비
1. `pip install -r requirements.txt`, ffmpeg 설치, 한글 폰트(`fonts-nanum`) 설치
2. `export ANTHROPIC_API_KEY=...` (대본 생성용)
3. 업로드하려면 Google Cloud에서 YouTube Data API v3 사용 설정 후 OAuth 클라이언트(데스크톱) JSON을
   `client_secret.json`으로 저장 → 첫 실행 때 브라우저 로그인 1회

## 실행
- 시험 제작(키·네트워크 불필요): `python pipeline.py --dry-run`
- 제작만: `python pipeline.py`
- 제작+업로드: `python pipeline.py --upload --limit 1`

## 주의
- 기본 공개 범위는 `private`. 결과를 확인한 뒤 `config.yaml`의 `privacy`를 바꾸세요.
- 인증 심사 전 Google 프로젝트로 올린 영상은 YouTube가 비공개로 강제할 수 있습니다.
- 상품 정보에 없는 내용을 대본에 넣지 않도록 프롬프트에 제한이 걸려 있지만, 업로드 전 확인을 권장합니다.

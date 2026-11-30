# shorts-media — 허락받은 영상으로 만드는 쿠팡 파트너스 쇼츠

다른 크리에이터에게 **사용 허락을 받은 영상만** 조합해서 에피소드형 쇼츠를 만듭니다.
허락 기록과 증거 캡처가 없는 클립은 편집 단계에서 자동으로 막힙니다.

## 준비 (처음 한 번)

```bash
pip install -r requirements.txt      # ffmpeg도 설치되어 있어야 합니다
```
`channel.yaml`에 내 채널 이름을 적어 주세요. 한글 폰트는 자동으로 찾고, 못 찾으면 `font`에 경로를 적으면 됩니다.

## 1단계 — 후보 영상 등록 & DM 보내기

```bash
python tools/tracker.py add --platform tiktok --handle @mochi_cat --url https://www.tiktok.com/... --lang ko
python tools/tracker.py dm c001        # 요청 DM 문구 출력 → 복사해서 보내기 (ko/en/zh)
python tools/tracker.py dm all         # 아직 안 보낸 후보 전체 문구
python tools/tracker.py requested c001 # 보낸 뒤 기록
```

## 2단계 — 답장 기록

```bash
# 허락 DM을 캡처해서 permissions/proof/ 에 저장한 뒤 (증거 없으면 등록 불가)
python tools/tracker.py grant c001 --proof permissions/proof/c001.png --file clips/c001.mp4
python tools/tracker.py deny c002
python tools/tracker.py followup       # 7일 넘게 답 없는 요청
python tools/tracker.py list --status granted
```
원작자가 받은 원본 파일은 `clips/`에 넣어 주세요. 원본을 못 받았다면 원작자가 허락한 범위에서 직접 받은 파일을 씁니다.

**철회 요청이 오면**: `python tools/tracker.py revoke c001` → 그 클립을 쓴 영상 목록이 나오니 업로드처에서 내려 주세요.

## 3단계 — 에피소드 만들기

`episodes/hidehouse_vs_box.yaml`을 복사해서 클립 id, 자막, 상품 키워드를 채웁니다.

```bash
python tools/build_episode.py episodes/내에피소드.yaml --check   # 검사만
python tools/build_episode.py episodes/내에피소드.yaml
```
결과물은 `output/<에피소드>/`에 생깁니다.
- `<에피소드>.mp4` — 1080×1920, 3~4초 컷, 반복 구조, 자막, 출처 표기
- `post.txt` — 캡션, 해시태그, 고정 댓글(쿠팡 고지 문구 포함), 출처 목록, 상품 검색 키워드
- `manifest.json` — 사용한 클립 기록 (철회 대응용)

## 에피소드 공식

1. **0~3초 훅**: 카메라를 빤히 보는 눈 맞춤 장면
2. **3~4초 컷 전개**: 자막으로 이야기 진행
3. **반전**: 마지막 컷에서 결말
4. **반복(loops: 2)**: 끝까지 보기, 다시 보기 비율 올리기
5. **제품은 화면에 직접 안 나옴**: 마지막 자막과 고정 댓글로 "영상 속 아이템"을 안내

## 꼭 지킬 것

- 출처 표기는 영상 화면(자동)과 설명란(`post.txt`) 둘 다
- 쿠팡 파트너스 고지 문구는 링크가 들어가는 모든 곳에
- `clips/`, `permissions/proof/`, `output/`은 git에 올리지 않습니다 (원작자 파일과 DM 캡처 보호)

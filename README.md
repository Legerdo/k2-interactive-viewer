<div align="center">

# K2 소총 인터랙티브 뷰어

대한민국 K2 소총을 브라우저에서 돌려 보고, 분해·결합하고, 작동시켜 보는 3D 뷰어

[![Live Demo](https://img.shields.io/badge/Live_Demo-GitHub_Pages-dcaa45?style=for-the-badge)](https://legerdo.github.io/k2-interactive-viewer/)

![three.js](https://img.shields.io/badge/three.js-0.188-000000?logo=threedotjs&logoColor=white)
![Blender](https://img.shields.io/badge/Blender-5.2-e87d0d?logo=blender&logoColor=white)
![Sculta](https://img.shields.io/badge/Sculta-0.6.0-5c6446)
![Model license](https://img.shields.io/badge/model-CC_BY--SA_4.0-lightgrey)

<a href="https://legerdo.github.io/k2-interactive-viewer/">
  <img src="images/field-strip.gif" alt="K2 소총이 단계별로 분해되는 화면" width="760">
</a>

</div>

설치 없이 [데모 페이지](https://legerdo.github.io/k2-interactive-viewer/)를 열면 됩니다. 저장소의 `docs/index.html` 하나만 내려받아 열어도 동작합니다.

## 목차

- [기능](#기능)
- [조작법](#조작법)
- [렌더](#렌더)
- [만든 방법](#만든-방법)
- [직접 빌드하기](#직접-빌드하기)
- [범위와 한계](#범위와-한계)
- [출처와 라이선스](#출처와-라이선스)

## 기능

### 둘러보기

부품을 누르면 이름과 역할이 나옵니다. 부품 펼치기, 내부 투시, 개머리판 접기, 윗총몸 열기를 할 수 있습니다.

| 전체 | 각인과 조정간 | 부품 펼치기 |
|:---:|:---:|:---:|
| <img src="images/explore.jpg" alt="둘러보기 화면"> | <img src="images/markings.jpg" alt="총몸 각인과 조정간"> | <img src="images/explode.jpg" alt="부품을 펼친 화면"> |

### 분해·결합

16단계를 골라 보거나 자동으로 재생합니다. **직접 눌러서**를 켜면 빛나는 부품을 눌러 분해하고, 거꾸로 결합합니다.

| 윗총몸 열기 | 분해 완료 |
|:---:|:---:|
| <img src="images/open.jpg" alt="윗총몸을 연 화면"> | <img src="images/layout.jpg" alt="분해한 부품에 이름표가 붙은 화면"> |

### 작동·발사

안전, 단발, 점사, 연발을 고르고 방아쇠를 당깁니다. 탄피가 튀어나와 바닥에 구르고, 30발을 다 쏘면 노리쇠가 뒤에 고정됩니다.

<div align="center">
  <img src="images/slow-motion.gif" alt="내부 투시 상태에서 1/20 속도로 본 한 발의 작동 순환" width="760">
  <br>
  <sub>내부 투시 + 1/20 속도: 노리쇠, 가스피스톤, 탄창 속 탄</sub>
</div>

<br>

| 연발 | 내부 투시 |
|:---:|:---:|
| <img src="images/casings.jpg" alt="연발 사격과 바닥의 탄피"> | <img src="images/xray.jpg" alt="내부가 비치는 화면"> |

## 조작법

| 입력 | 동작 |
|---|---|
| 끌기 / 휠 / 오른쪽 끌기 | 회전 / 확대 / 이동 |
| <kbd>X</kbd> | 내부 투시 |
| <kbd>F</kbd> | 개머리판 접기 (둘러보기) |
| <kbd>←</kbd> <kbd>→</kbd> | 이전·다음 단계 (분해·결합) |
| <kbd>Space</kbd> | 방아쇠 (누르고 있으면 연발) |
| <kbd>1</kbd> <kbd>2</kbd> <kbd>3</kbd> <kbd>4</kbd> | 안전 / 단발 / 점사 / 연발 |
| <kbd>C</kbd> <kbd>B</kbd> <kbd>R</kbd> | 장전손잡이 / 노리쇠 멈치 / 탄창 교체 |
| <kbd>S</kbd> | 속도: 실시간 → 1/4 → 1/20 → 1/100 |

> [!TIP]
> 작동·발사 탭에서 <kbd>C</kbd> → <kbd>2</kbd> → <kbd>S</kbd> 두 번 → <kbd>X</kbd> → <kbd>Space</kbd> 순서로 누르면 위의 슬로모션 장면이 나옵니다.

## 렌더

Blender Cycles로 뽑은 정지 이미지입니다.

| <img src="renders/hero.jpg" alt="비스듬히 본 K2 렌더"> | <img src="renders/right.jpg" alt="우측면 렌더"> |
|:---:|:---:|
| <img src="renders/detail.jpg" alt="총몸 확대 렌더"> | <img src="renders/muzzle.jpg" alt="총구와 가늠쇠 렌더"> |

## 만든 방법

```mermaid
flowchart LR
  A["Sculta 스크립트<br>(*.sculta)"] --> B["GLB"]
  B --> C["Blender<br>모서리 다듬기, 분해 타임라인"]
  C --> D["three.js 뷰어<br>단일 HTML"]
  D --> E["GitHub Pages"]
```

형상은 [Sculta](https://github.com/wrong-nebula/sculta) 스크립트로 모델링했습니다. 외곽선은 측면 사진의 픽셀 좌표를 그대로 써서, 사진과의 옆모습 겹침이 98%입니다(탄창 제외).

```text
.
├── docs/index.html        # 배포되는 뷰어 (모델 포함)
├── *.sculta               # 모델 원본
├── gen_markings.py        # 총몸 각인 생성
├── export_web.py          # 웹용 모델 내보내기
├── anim.py, k2scene.py    # 분해 타임라인과 재질
├── finish.py              # 정지 렌더
├── web/                   # 뷰어 소스
├── renders/               # 정지 렌더
└── images/                # README 이미지
```

## 직접 빌드하기

Node.js 22 이상, Python(Pillow, OpenCV), Blender 5.2, Noto Sans KR 글꼴이 필요합니다.

```powershell
python gen_markings.py
npx -y sculta-3d@0.6.0 eval --unit mm --scene --out out/k2.glb k2.sculta
npx -y sculta-3d@0.6.0 eval --unit mm --scene --out out/rounds.glb k2_rounds.sculta
blender -b --factory-startup --python export_web.py
blender -b --factory-startup --python anim.py -- strip --export-web
cd web
npm ci
npm run build
```

뷰어만 고칠 때는 `web/`에서 `npm ci` 후 `npm run build`만 실행합니다.

## 범위와 한계

> [!IMPORTANT]
> 감상과 학습용 3D 모델입니다. 실제 총기의 정비나 제작 자료로 쓸 수 없습니다.

- 외형과 야전 분해 수준의 부품만 만들었습니다. 격발기구 내부는 없습니다.
- 폭과 내부 부품 치수는 추정값입니다.
- 발사 타이밍과 탄피 움직임은 근사값입니다.

## 출처와 라이선스

### 라이선스

- **3D 모델, 렌더, 스크린샷:** [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.ko). 외곽선의 기준으로 삼은 사진과 같은 라이선스입니다.
- **코드:** 아직 라이선스를 지정하지 않았습니다.
- **서드파티:** [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

### 참고 자료

사진과 설명서는 참고만 했고 저장소에 넣지 않았습니다.

- 외형: [Daewoo K2 rifle 1 noBG](https://commons.wikimedia.org/wiki/File:Daewoo_K2_rifle_1_noBG.png), Shotgunlee, CC BY-SA 4.0
- 우측면: [Daewoo K2 rifle 2](https://commons.wikimedia.org/wiki/File:Daewoo_K2_rifle_2.jpg), Shotgunlee, CC BY 3.0
- 분해 순서: DR200(K2 민수형) 사용설명서, [K2 분해 사진](https://regimentals.jugem.jp/?eid=1785)
- 제원: [Wikipedia: Daewoo Precision Industries K2](https://en.wikipedia.org/wiki/Daewoo_Precision_Industries_K2)

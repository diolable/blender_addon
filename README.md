# Blender Modeling Toolkit

3D 프린팅 모델링을 위한 파라메트릭 도형, Boolean 분할, 작업 컬렉션 관리 도구입니다.

## 설치

1. 릴리스 ZIP을 그대로 다운로드합니다.
2. Blender 환경설정의 Add-ons 화면에서 **Install from Disk…**를 선택해 ZIP을 열고 **Blender Modeling Toolkit**을 활성화합니다. 초기 Blender 4.x에서는 설치 버튼 이름이 **Install…**일 수 있습니다.
3. 3D 뷰포트에서 **N → Modeling Tools**를 엽니다. **T** 툴바에서는 도형과 Boolean 아이콘을 길게 눌러 도구를 고른 뒤 뷰포트를 클릭해 실행할 수 있습니다. 한 번만 실행하려면 N 패널의 버튼을 사용하세요.

## 사용

- **Primitives**로 Cube, Cylinder, Sphere, Cone, Circle, Plane을 3D 커서 위치에 추가합니다. 선택한 도형의 **Parameters**에서 원하는 값을 클릭해 세그먼트, 반지름, 높이 또는 크기를 변경합니다. 값은 Geometry Nodes 모디파이어에서도 바꿀 수 있습니다.
- Boolean 작업은 Object Mode에서 닫힌 메시 두 개를 선택합니다. 마지막으로 선택한 활성 오브젝트가 **A**, 나머지가 **B**입니다. **Union**, **Difference**, **Intersect**는 각각 합집합, A−B, 교집합을 Live 결과로 만듭니다.
- **Divide**는 A−B, 교집합, B−A를 즉시 독립 메시로 만듭니다. **Live Divide**는 원본의 위치, 크기, 파라미터, 모디파이어 변경을 결과에 반영합니다. 모든 Boolean은 Exact Solver를 사용합니다.
- Outliner에 번호가 붙은 작업과 **Sources**, **Results** 컬렉션이 생깁니다. N 패널의 **Boolean Job**에서 작업을 골라 이름을 바꾸고, **Show Sources**로 원본을 표시해 편집하거나, 각 결과를 따로 숨기고 표시할 수 있습니다. 원본은 작업 중 렌더에서 숨겨집니다.
- **Finalize**는 현재 결과를 고정합니다. 원본은 기존 컬렉션으로 복원하거나, 작업의 Sources 안에 숨겨 보관하거나, 다른 데이터에서 참조하지 않을 때만 삭제할 수 있습니다. 삭제 옵션으로도 참조 중인 원본은 복원합니다.
- **Object Tools**에 Origin to Geometry, Apply Scale, Join, Shade Smooth, Auto Smooth가 있습니다. 파라메트릭 도형의 메시를 직접 편집하려면 **Bake Primitive to Mesh**, Boolean 결과를 메시로 편집하려면 **Finalize**를 사용합니다. Merge by Distance와 Separate는 Edit Mode에서 표시됩니다.

## 검증과 제한

- **Check Closed Mesh**와 Boolean 사전 검사는 열린 경계, 비다양체 및 방향이 일치하지 않는 모서리, 고립 정점, 면적이 0인 면, 부피가 0인 셸을 확인합니다. 자기 교차, 벽 두께, 기계별 출력 가능 여부는 별도로 확인해야 합니다.
- Circle과 Plane은 기본 상태가 열린 도형입니다. 닫힌 입체로 만든 뒤 Boolean에 사용하세요.
- Divide는 세 결과 모두 부피가 있어야 합니다. 떨어져 있거나, 한 입체가 다른 입체를 완전히 포함해 빈 결과가 생기거나, 맞닿은 지점에서 비다양체 결과가 나오면 취소합니다. Live 결과가 나중에 비게 되면 형상을 수정한 후 Finalize를 다시 실행하세요.
- Blender 4.3.2의 백그라운드 실행과 Blender 5.2.5 LTS의 Python 런타임에서 동작을 검증했습니다. 4.x의 다른 버전과 실제 GUI 마우스 조작은 별도로 검증하지 않았습니다.

개발 테스트는 저장소 루트에서 실행합니다.

```sh
blender --background --factory-startup --python-exit-code 1 --python tests/smoke.py
```

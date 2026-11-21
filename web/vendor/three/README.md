# three.js（随仓库提交，离线可用）

- 版本：**0.185.1**（r185，MIT 许可，见 `LICENSE`）
- 来源：npm 包 `three@0.185.1`（`npm pack three@0.185.1`，tarball sha1 `63e9e241a17b101e211965121a017b4b4d8054ae`），文件原样复制，没有改动。
- 为什么不是更新的版本：从 0.186 起 npm 包里不再带压缩过的构建文件（`*.min.js`），0.185.1 是最后一个带的。

## 复制了什么

| 这里的路径 | npm 包里的路径 |
|---|---|
| `three.module.min.js` | `build/three.module.min.js`（入口，WebGL 渲染器） |
| `three.core.min.js` | `build/three.core.min.js`（入口文件 `import` 它，必须放在同一目录） |
| `addons/controls/OrbitControls.js` | `examples/jsm/controls/OrbitControls.js` |
| `addons/loaders/GLTFLoader.js` | `examples/jsm/loaders/GLTFLoader.js` |
| `addons/utils/BufferGeometryUtils.js` | `examples/jsm/utils/BufferGeometryUtils.js`（GLTFLoader 用） |
| `addons/utils/SkeletonUtils.js` | `examples/jsm/utils/SkeletonUtils.js`（GLTFLoader 用） |
| `addons/lines/Line2.js` | `examples/jsm/lines/Line2.js` |
| `addons/lines/LineSegments2.js` | `examples/jsm/lines/LineSegments2.js` |
| `addons/lines/LineGeometry.js` | `examples/jsm/lines/LineGeometry.js` |
| `addons/lines/LineSegmentsGeometry.js` | `examples/jsm/lines/LineSegmentsGeometry.js` |
| `addons/lines/LineMaterial.js` | `examples/jsm/lines/LineMaterial.js` |
| `LICENSE` | `LICENSE` |

`addons/` 里的文件用 `from 'three'` 引入核心库，其余都是相对路径，所以页面必须先声明下面的 import map。

## 页面要声明的 import map

放在所有 `<script type="module">` 之前：

```html
<script type="importmap">
{"imports": {"three": "/vendor/three/three.module.min.js", "three/addons/": "/vendor/three/addons/"}}
</script>
```

之后在模块里：

```js
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
```

## 规则

- 运行时不从 CDN 加载任何东西；要用别的 addon，从同一版本的 npm 包里复制，并把它 `import` 的文件一起带上。
- 不带 DRACO / KTX2 / Meshopt 解码器：`web/models/` 里的 GLB 不要用这些压缩。
- 升级版本时整个文件夹一起换，并更新本文件、`AGENTS.md` 和 `tests/ws_smoke.py` 里的版本号。

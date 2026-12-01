# 平台红线（公众号编辑器合规清单）

样式在公众号编辑器里丢失的根因。**校验脚本 `scripts/validate_gzh_html.py` 会确定性检查本节内容，ERROR 清零才算完成；半角标点 WARNING 同样修到 0 再交付**（这是实际使用中最高频的返工点）。

## 禁止（用了这些，粘贴后会被编辑器丢弃或报错）

- `<style>` / `<script>` / `<div>` 标签
- `class` / `id` 属性
- `position: fixed / absolute / sticky`
- `float`
- `@media` / `@keyframes`
- `display: grid`
- CSS 变量（`var(--xxx)`）
- 外部字体 / 外部 CSS 引用

## 必须

- 样式全部**内联**在 `style` 属性里
- 所有文字节点用 `<span leaf="">文字</span>` 包裹（否则粘贴后样式丢失）
- 中文全角标点（，。！？：；""''（）—— …）；**例外**：代码块、行内代码、英文专名/URL/代码标识符内部保持原样

## 可用

- `display: flex`（有限使用）
- `linear-gradient`
- `border-radius`
- `box-shadow`
- 标签：`<section>` / `<p>` / `<span>` / `<strong>` / `<img>` / `<h3>`

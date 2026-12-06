(() => {
  const IMAGE_EXTS = new Set([".png", ".jpg", ".jpeg", ".gif", ".webp"]);

  const fileInput = document.getElementById("file-input");
  const dirInput = document.getElementById("dir-input");
  const loadSampleBtn = document.getElementById("load-sample");
  const themeSelect = document.getElementById("theme-select");
  const densitySelect = document.getElementById("density-select");
  const autoSplitBtn = document.getElementById("auto-split-btn");
  const undoSplitBtn = document.getElementById("undo-split-btn");
  const insertBreakBtn = document.getElementById("insert-break-btn");
  const renderBtn = document.getElementById("render-btn");
  const downloadBtn = document.getElementById("download-btn");
  const markdownInput = document.getElementById("markdown-input");
  const sourceName = document.getElementById("source-name");
  const editorStats = document.getElementById("editor-stats");
  const assetStats = document.getElementById("asset-stats");
  const previewStatus = document.getElementById("preview-status");
  const previewMeta = document.getElementById("preview-meta");
  const alertBox = document.getElementById("alert-box");
  const emptyPreview = document.getElementById("empty-preview");
  const previewFrame = document.getElementById("preview-frame");

  const state = {
    title: "未命名",
    sampleMarkdown: "",
    sampleTitle: "markdown-template",
    useSampleAssets: false,
    images: {},
    latestHtml: null,
    hasRendered: false,
    preSplitSnapshot: null,
    revision: 0,
  };

  function fileExt(name) {
    const idx = name.lastIndexOf(".");
    return idx >= 0 ? name.slice(idx).toLowerCase() : "";
  }

  function fileStem(name) {
    return name.replace(/\.[^.]+$/, "") || "slides";
  }

  function updateEditorStats() {
    const text = markdownInput.value;
    const lines = text ? text.split(/\r\n|\r|\n/).length : 0;
    editorStats.textContent = `${text.length} 字符 / ${lines} 行`;

    const imageKeys = Object.keys(state.images);
    if (state.useSampleAssets && imageKeys.length > 0) {
      assetStats.textContent = `已关联内置示例配图目录，另加载 ${imageKeys.length} 张本地图片`;
    } else if (state.useSampleAssets) {
      assetStats.textContent = "已关联内置示例配图目录";
    } else if (imageKeys.length > 0) {
      assetStats.textContent = `已加载 ${imageKeys.length} 张本地图片`;
    } else {
      assetStats.textContent = "未附加本地图片";
    }
  }

  function showAlert(kind, summary, items = []) {
    alertBox.hidden = false;
    alertBox.className = `alert-box ${kind === "error" ? "is-error" : "is-warning"}`;
    alertBox.textContent = "";

    const header = document.createElement("div");
    header.textContent = summary;
    alertBox.appendChild(header);

    if (items.length > 0) {
      const list = document.createElement("ul");
      for (const item of items) {
        const li = document.createElement("li");
        li.textContent = item;
        list.appendChild(li);
      }
      alertBox.appendChild(list);
    }
  }

  function clearAlert() {
    alertBox.hidden = true;
    alertBox.textContent = "";
  }

  function markPreviewStale() {
    state.revision += 1;
    state.latestHtml = null;
    downloadBtn.disabled = true;
    if (state.hasRendered) {
      previewStatus.className = "status-badge status-stale";
      previewStatus.textContent = "预览已过期";
      previewMeta.textContent = "源稿或排版选项已修改，请重新生成预览后再下载";
    } else {
      previewStatus.className = "status-badge status-idle";
      previewStatus.textContent = "待生成";
      previewMeta.textContent = "点击「生成预览」查看分页效果";
    }
  }

  function readFileAsDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.onerror = () => reject(new Error(`读取文件失败：${file.name}`));
      reader.readAsDataURL(file);
    });
  }

  function normalizePath(path) {
    return path.replace(/\\/g, "/").replace(/^\.\//, "");
  }

  async function loadSingleMarkdown(file) {
    const text = await file.text();
    clearSplitUndo();
    state.title = fileStem(file.name);
    state.useSampleAssets = false;
    state.images = {};
    sourceName.textContent = file.name;
    markdownInput.value = text;
    clearAlert();
    updateEditorStats();
    markPreviewStale();
  }

  async function loadDirectoryFiles(fileList) {
    const files = [...fileList];
    const mdFiles = files.filter((file) => {
      const ext = fileExt(file.name);
      return ext === ".md" || ext === ".markdown";
    });
    const imageFiles = files.filter((file) => IMAGE_EXTS.has(fileExt(file.name)));

    if (mdFiles.length === 0 && imageFiles.length === 0) {
      showAlert("error", "所选文件里没有找到 .md 文稿或支持的图片（PNG/JPEG/GIF/WebP）。");
      return;
    }

    let mdFile = null;
    let basePrefix = "";
    if (mdFiles.length > 0) {
      mdFiles.sort((a, b) => (a.webkitRelativePath || a.name).length - (b.webkitRelativePath || b.name).length);
      mdFile = mdFiles[0];
      const fullRel = normalizePath(mdFile.webkitRelativePath || mdFile.name);
      const slash = fullRel.lastIndexOf("/");
      basePrefix = slash >= 0 ? fullRel.slice(0, slash + 1) : "";
    }

    const nextImages = mdFile ? {} : { ...state.images };
    for (const img of imageFiles) {
      let rel = normalizePath(img.webkitRelativePath || img.name);
      if (basePrefix && rel.startsWith(basePrefix)) {
        rel = rel.slice(basePrefix.length);
      }
      nextImages[rel] = await readFileAsDataUrl(img);
    }

    const text = mdFile ? await mdFile.text() : null;
    clearSplitUndo();
    state.images = nextImages;
    if (mdFile) {
      state.title = fileStem(mdFile.name);
      state.useSampleAssets = false;
      sourceName.textContent = mdFile.name;
      markdownInput.value = text;
    }

    clearAlert();
    if (mdFiles.length > 1) {
      showAlert("warning", `目录内共有 ${mdFiles.length} 个 Markdown 文件，已载入：${mdFile.name}`);
    }
    updateEditorStats();
    markPreviewStale();
  }

  async function generatePreview() {
    clearAlert();
    if (!markdownInput.value.trim()) {
      previewStatus.className = "status-badge status-error";
      previewStatus.textContent = "内容为空";
      previewMeta.textContent = "请先输入或导入 Markdown 内容";
      downloadBtn.disabled = true;
      showAlert("error", "请先输入或导入 Markdown 内容。");
      return;
    }

    renderBtn.disabled = true;
    downloadBtn.disabled = true;
    const prevLabel = renderBtn.textContent;
    const revision = state.revision;
    renderBtn.textContent = "生成中...";

    try {
      const payloadText = JSON.stringify({
        markdown: markdownInput.value,
        theme: themeSelect.value,
        density: densitySelect.value || "standard",
        title: state.title,
        useSampleAssets: state.useSampleAssets,
        images: state.images,
      });
      if (new Blob([payloadText]).size > 20 * 1024 * 1024) {
        throw new Error("请求体积超过 20 MB 限制，请减少或压缩本地图片后重试。");
      }
      const response = await fetch("/api/render", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payloadText,
      });
      const data = await response.json();
      if (revision !== state.revision) {
        return;
      }
      if (!response.ok) {
        throw new Error(data.error || "生成失败");
      }

      state.latestHtml = data.html;
      state.hasRendered = true;

      emptyPreview.hidden = true;
      previewFrame.hidden = false;
      previewFrame.srcdoc = data.html;

      downloadBtn.disabled = false;
      const themeLabel = themeSelect.options[themeSelect.selectedIndex]?.textContent || data.theme;
      const densityLabel = densitySelect.options[densitySelect.selectedIndex]?.textContent || "标准";
      previewStatus.className = "status-badge status-ready";
      previewStatus.textContent = `已生成 ${data.pageCount} 页`;
      previewMeta.textContent = `当前主题：${themeLabel}｜密度：${densityLabel}，可下载离线 HTML`;

      const notices = [];
      if (Array.isArray(data.warnings)) {
        notices.push(...data.warnings);
      }
      if (Array.isArray(data.densePages) && data.densePages.length > 0) {
        const options = data.density === "compact" ? "「智能拆页」" : "「智能拆页」或切换「紧凑」密度";
        for (const item of data.densePages) {
          notices.push(
            `第 ${item.page} 页内容较多（约 ${item.estimatedLines} 行 / ${item.chars} 字），可能出现滚动条。需要时可使用 ${options}。`
          );
        }
      }
      if (notices.length > 0) {
        showAlert("warning", "预览生成成功，以下页面建议关注：", notices);
      }
    } catch (error) {
      if (revision !== state.revision) {
        return;
      }
      state.latestHtml = null;
      downloadBtn.disabled = true;
      previewStatus.className = "status-badge status-error";
      previewStatus.textContent = "生成失败";
      previewMeta.textContent = "生成失败，请修正源稿或排版选项后重试";
      showAlert("error", error.message || "生成失败，请检查输入内容。");
    } finally {
      renderBtn.disabled = false;
      renderBtn.textContent = prevLabel;
    }
  }

  async function autoSplitMarkdown() {
    clearAlert();
    if (!markdownInput.value.trim()) {
      showAlert("error", "请先输入或导入 Markdown 内容。");
      return;
    }

    autoSplitBtn.disabled = true;
    const revision = state.revision;
    try {
      const response = await fetch("/api/split", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          markdown: markdownInput.value,
          density: densitySelect.value || "standard",
          splitH3: true,
        }),
      });
      const data = await response.json();
      if (revision !== state.revision) {
        return;
      }
      if (!response.ok) {
        throw new Error(data.error || "自动拆页失败");
      }
      if (!data.insertedBreaks) {
        showAlert("warning", "未找到可自动拆分的位置。长段落、表格或代码块可在源稿中手动分段。");
        return;
      }

      state.preSplitSnapshot = markdownInput.value;
      undoSplitBtn.hidden = false;
      markdownInput.value = data.markdown;
      updateEditorStats();
      markPreviewStale();
      showAlert(
        "warning",
        `已自动插入 ${data.insertedBreaks} 处分页符（可点击「撤销拆页」还原），请重新点击「生成预览」查看效果。`
      );
    } catch (error) {
      if (revision === state.revision) {
        showAlert("error", error.message || "自动拆页失败。");
      }
    } finally {
      autoSplitBtn.disabled = false;
    }
  }

  function undoAutoSplit() {
    if (state.preSplitSnapshot === null) {
      return;
    }
    markdownInput.value = state.preSplitSnapshot;
    clearSplitUndo();
    clearAlert();
    updateEditorStats();
    markPreviewStale();
  }

  function clearSplitUndo() {
    state.preSplitSnapshot = null;
    undoSplitBtn.hidden = true;
  }

  function insertPageBreakAtCursor() {
    const start = markdownInput.selectionStart ?? markdownInput.value.length;
    const end = markdownInput.selectionEnd ?? start;
    const before = markdownInput.value.slice(0, start);
    const after = markdownInput.value.slice(end);
    const prefix = before && !before.endsWith("\n\n") ? (before.endsWith("\n") ? "\n" : "\n\n") : "";
    const suffix = after && !after.startsWith("\n\n") ? (after.startsWith("\n") ? "\n" : "\n\n") : "";
    const snippet = `${prefix}---${suffix || "\n\n"}`;
    markdownInput.value = before + snippet + after;
    clearSplitUndo();
    const cursor = before.length + snippet.length;
    markdownInput.focus();
    markdownInput.setSelectionRange(cursor, cursor);
    updateEditorStats();
    markPreviewStale();
  }

  function downloadCurrentHtml() {
    if (!state.latestHtml) {
      return;
    }
    const blob = new Blob([state.latestHtml], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${state.title || "slides"}.html`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function bootstrap() {
    try {
      const response = await fetch("/api/bootstrap");
      const data = await response.json();
      for (const theme of data.themes || []) {
        const option = document.createElement("option");
        option.value = theme.id;
        option.textContent = `${theme.label}（${theme.id}）`;
        themeSelect.appendChild(option);
      }
      themeSelect.value = data.defaultTheme || "report-light";

      for (const density of data.densities || []) {
        const option = document.createElement("option");
        option.value = density.id;
        option.textContent = density.label;
        densitySelect.appendChild(option);
      }
      densitySelect.value = data.defaultDensity || "standard";

      state.sampleMarkdown = data.sampleMarkdown || "";
      state.sampleTitle = data.sampleTitle || "markdown-template";
      if (new URLSearchParams(location.search).get("demo") === "1" && state.sampleMarkdown) {
        loadSampleBtn.click();
        await generatePreview();
      }
    } catch {
      showAlert("error", "无法连接本地转换服务，请确认服务已启动。");
    }
    updateEditorStats();
  }

  fileInput.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (file) {
      try {
        await loadSingleMarkdown(file);
      } catch (error) {
        showAlert("error", error?.message || "读取 Markdown 文件失败。");
      }
    }
    fileInput.value = "";
  });

  dirInput.addEventListener("change", async () => {
    if (dirInput.files && dirInput.files.length > 0) {
      try {
        await loadDirectoryFiles(dirInput.files);
      } catch (error) {
        showAlert("error", error?.message || "读取文稿目录失败。");
      }
    }
    dirInput.value = "";
  });

  loadSampleBtn.addEventListener("click", () => {
    if (!state.sampleMarkdown) {
      showAlert("error", "未找到内置语法模板。");
      return;
    }
    state.title = state.sampleTitle;
    state.useSampleAssets = true;
    state.images = {};
    clearSplitUndo();
    sourceName.textContent = `${state.sampleTitle}.md`;
    markdownInput.value = state.sampleMarkdown;
    clearAlert();
    updateEditorStats();
    markPreviewStale();
  });

  markdownInput.addEventListener("input", () => {
    clearSplitUndo();
    updateEditorStats();
    markPreviewStale();
  });

  markdownInput.addEventListener("dragover", (event) => {
    event.preventDefault();
    markdownInput.classList.add("drag-over");
  });

  markdownInput.addEventListener("dragleave", () => {
    markdownInput.classList.remove("drag-over");
  });

  markdownInput.addEventListener("drop", async (event) => {
    event.preventDefault();
    markdownInput.classList.remove("drag-over");
    const files = [...(event.dataTransfer?.files || [])];
    if (files.length === 0) {
      return;
    }
    try {
      if (files.length === 1 && [".md", ".markdown"].includes(fileExt(files[0].name))) {
        await loadSingleMarkdown(files[0]);
        return;
      }
      await loadDirectoryFiles(files);
    } catch (error) {
      showAlert("error", error?.message || "读取拖入文件失败。");
    }
  });

  themeSelect.addEventListener("change", markPreviewStale);
  densitySelect.addEventListener("change", markPreviewStale);
  autoSplitBtn.addEventListener("click", autoSplitMarkdown);
  undoSplitBtn.addEventListener("click", undoAutoSplit);
  insertBreakBtn.addEventListener("click", insertPageBreakAtCursor);
  renderBtn.addEventListener("click", generatePreview);
  downloadBtn.addEventListener("click", downloadCurrentHtml);

  bootstrap();
})();

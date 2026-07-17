document.getElementById('send').addEventListener('click', async () => {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    const status = document.getElementById('status');

    document.getElementById('send').disabled = true;
    status.innerText = "ダウンロード中...";

    chrome.downloads.download({
      url: `http://localhost:8000/download?url=${tab.url}`,
    }, (downloadId) => {
        document.getElementById('send').disabled = false;

        if (chrome.runtime.lastError) {
            status.innerText = "エラー: " + chrome.runtime.lastError.message;
        } else {
            status.innerText = "保存成功";
        }
    });
});

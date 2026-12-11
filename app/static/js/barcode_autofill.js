/**
 * MediStock Intelligence - Reusable Fast Barcode Auto-Fill Utility
 * Supports:
 *   1. Direct Mobile Camera Capture (capture="environment", works over HTTP & HTTPS)
 *   2. Live Webcam / Phone Camera Stream (html5-qrcode + zxing-cpp/OpenCV frame polling)
 *   3. Wireless Phone-to-PC Scanner Bridge (poll /products/api/mobile-scan-poll)
 *   4. USB Barcode Scanner / Fast Manual Input
 */
window.MediStockBarcode = (() => {
    let modalQr = null;
    let modalScanning = false;
    let modalFrameTimer = null;
    let modalFrameInFlight = false;
    let modalMobilePollTimer = null;
    let modalLastMobileSeq = null;
    let activeCallback = null;
    let bsModal = null;

    function playBeep() {
        try {
            const ctx = new (window.AudioContext || window.webkitAudioContext)();
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = "sine";
            osc.frequency.value = 1046;
            gain.gain.value = 0.08;
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            setTimeout(() => {
                osc.stop();
                ctx.close();
            }, 110);
        } catch (e) {}
    }

    async function lookupCode(code) {
        const clean = (code || "").trim();
        if (!clean) return null;
        const resp = await fetch(`/products/api/barcode-lookup?barcode=${encodeURIComponent(clean)}`);
        return await resp.json();
    }

    function captureVideoBlob(containerId) {
        return new Promise((resolve) => {
            const video = document.querySelector(`#${containerId} video`);
            if (!video || video.readyState < 2 || !video.videoWidth || !video.videoHeight) {
                resolve(null);
                return;
            }
            const canvas = document.createElement("canvas");
            canvas.width = video.videoWidth;
            canvas.height = video.videoHeight;
            const ctx = canvas.getContext("2d");
            ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
            canvas.toBlob((blob) => resolve(blob), "image/jpeg", 0.9);
        });
    }

    async function stopModalCamera() {
        if (modalFrameTimer) {
            clearInterval(modalFrameTimer);
            modalFrameTimer = null;
        }
        if (modalMobilePollTimer) {
            clearInterval(modalMobilePollTimer);
            modalMobilePollTimer = null;
        }
        modalFrameInFlight = false;
        if (modalQr && modalScanning) {
            try {
                await modalQr.stop();
            } catch (e) {}
            modalScanning = false;
        }
    }

    async function handleModalDetection(code, preloadedData = null) {
        const statusEl = document.getElementById("modalCamStatus");
        playBeep();
        if (statusEl) {
            statusEl.innerHTML = `<span class="text-success fw-semibold">Detected: <code>${code}</code></span>`;
        }
        await stopModalCamera();
        if (bsModal) bsModal.hide();
        if (activeCallback) await activeCallback(code, preloadedData);
    }

    async function startMobileBridgePolling() {
        if (modalLastMobileSeq === null) {
            try {
                const initResp = await fetch("/products/api/mobile-scan-poll?since=0");
                const initData = await initResp.json();
                modalLastMobileSeq = initData.seq || 0;
            } catch (e) {
                modalLastMobileSeq = 0;
            }
        }
        modalMobilePollTimer = setInterval(async () => {
            try {
                const resp = await fetch(`/products/api/mobile-scan-poll?since=${modalLastMobileSeq}`);
                const data = await resp.json();
                if (data.has_new && data.barcode) {
                    modalLastMobileSeq = data.seq;
                    await handleModalDetection(data.barcode, data);
                }
            } catch (e) {}
        }, 1000);
    }

    async function startModalCamera(cameraIdOrConfig) {
        const statusEl = document.getElementById("modalCamStatus");
        const readerEl = document.getElementById("modalBarcodeReader");
        if (typeof Html5Qrcode === "undefined") {
            readerEl.innerHTML = '<span class="text-muted small d-block py-4">Use the green Mobile Camera button above or scan the QR code below with your phone.</span>';
            return;
        }
        await stopModalCamera();
        startMobileBridgePolling();

        if (!window.isSecureContext) {
            readerEl.innerHTML = '<span class="text-muted small d-block py-4">Live stream needs HTTPS on mobile. Tap the green <strong>Scan with Mobile Camera</strong> button above!</span>';
            statusEl.innerHTML = '<span class="text-info">Mobile photo capture &amp; QR wireless scanner are active.</span>';
            return;
        }

        try {
            modalQr = modalQr || new Html5Qrcode("modalBarcodeReader");
            await modalQr.start(
                cameraIdOrConfig || { facingMode: "environment" },
                {
                    fps: 15,
                    videoConstraints: { width: { ideal: 1280 }, height: { ideal: 720 } },
                },
                async (decodedText) => {
                    if (!modalScanning) return;
                    await handleModalDetection(decodedText, null);
                }
            );
            modalScanning = true;
            statusEl.textContent = "Live camera active (JS + Python ZXing/OpenCV) or snap with Mobile Camera.";

            modalFrameTimer = setInterval(async () => {
                if (!modalScanning || modalFrameInFlight) return;
                modalFrameInFlight = true;
                try {
                    const blob = await captureVideoBlob("modalBarcodeReader");
                    if (!blob || !modalScanning) return;
                    const fd = new FormData();
                    fd.append("barcode_image", blob, "frame.jpg");
                    const resp = await fetch("/products/api/barcode-image", { method: "POST", body: fd });
                    const data = await resp.json();
                    if (data.decoded && data.barcode && modalScanning) {
                        await handleModalDetection(data.barcode, data);
                    }
                } catch (e) {
                } finally {
                    modalFrameInFlight = false;
                }
            }, 850);
        } catch (err) {
            readerEl.innerHTML = '<span class="text-muted small d-block py-4">Webcam unavailable. Tap the green <strong>Scan with Mobile Camera</strong> button or scan the QR with your phone.</span>';
            statusEl.innerHTML = `<span class="text-warning">${err}</span>`;
        }
    }

    function ensureModalWired() {
        const modalEl = document.getElementById("globalBarcodeModal");
        if (!modalEl || modalEl.dataset.wired === "1") return;
        modalEl.dataset.wired = "1";
        bsModal = bootstrap.Modal.getOrCreateInstance(modalEl);

        const camSelect = document.getElementById("modalCameraSelect");
        const imgInput = document.getElementById("modalBarcodeImageInput");
        const statusEl = document.getElementById("modalCamStatus");

        modalEl.addEventListener("shown.bs.modal", async () => {
            if (typeof Html5Qrcode === "undefined" || !window.isSecureContext) {
                await startModalCamera(null);
                return;
            }
            try {
                const cameras = await Html5Qrcode.getCameras();
                if (cameras && cameras.length > 0) {
                    camSelect.innerHTML = "";
                    let preferred = cameras[0].id;
                    cameras.forEach((c) => {
                        const opt = document.createElement("option");
                        opt.value = c.id;
                        opt.textContent = c.label || `Camera ${camSelect.length + 1}`;
                        camSelect.appendChild(opt);
                        if (/back|rear|environment/i.test(c.label || "")) {
                            preferred = c.id;
                        }
                    });
                    camSelect.value = preferred;
                    if (cameras.length > 1) camSelect.classList.remove("d-none");
                    await startModalCamera(preferred);
                } else {
                    await startModalCamera({ facingMode: "environment" });
                }
            } catch (e) {
                await startModalCamera({ facingMode: "environment" });
            }
        });

        modalEl.addEventListener("hidden.bs.modal", async () => {
            await stopModalCamera();
        });

        camSelect.addEventListener("change", () => {
            if (camSelect.value) startModalCamera(camSelect.value);
        });

        imgInput.addEventListener("change", async () => {
            const file = imgInput.files && imgInput.files[0];
            if (!file) return;
            statusEl.innerHTML = '<span class="spinner-border spinner-border-sm text-success me-1"></span>Decoding barcode photo...';

            const fd = new FormData();
            fd.append("barcode_image", file);
            const resp = await fetch("/products/api/barcode-image", { method: "POST", body: fd });
            const data = await resp.json();
            imgInput.value = "";
            if (data.decoded) {
                await handleModalDetection(data.barcode, data);
                return;
            }
            statusEl.innerHTML = `<span class="text-warning">${data.error || "No barcode detected in image."}</span>`;
        });
    }

    function openScanner(onDetected) {
        ensureModalWired();
        activeCallback = onDetected;
        if (bsModal) bsModal.show();
    }

    function attach({ inputId, scanBtnId, statusId, onResult }) {
        const inputEl = document.getElementById(inputId);
        const btnEl = document.getElementById(scanBtnId);
        const statusEl = statusId ? document.getElementById(statusId) : null;

        async function processCode(code, preloadedData = null) {
            const clean = (code || "").trim();
            if (!clean) return;
            if (inputEl) inputEl.value = clean;
            if (statusEl) {
                statusEl.innerHTML = '<span class="spinner-border spinner-border-sm text-primary me-1"></span>Looking up barcode...';
            }
            const data = preloadedData || (await lookupCode(clean));
            if (onResult) await onResult(clean, data);
        }

        if (btnEl) {
            btnEl.addEventListener("click", () => {
                openScanner(processCode);
            });
        }

        if (inputEl) {
            inputEl.addEventListener("keydown", (e) => {
                if (e.key === "Enter") {
                    e.preventDefault();
                    processCode(inputEl.value);
                }
            });
            let debounceTimer = null;
            inputEl.addEventListener("input", () => {
                clearTimeout(debounceTimer);
                const val = inputEl.value.trim();
                if (val.length >= 8) {
                    debounceTimer = setTimeout(() => processCode(val), 450);
                }
            });
        }

        return { processCode };
    }

    return { attach, openScanner, lookupCode, playBeep, captureVideoBlob };
})();

# Linux pool miner preview

This standalone GTK 3 companion runs the official Linux x86_64 CLI. It supports a single TLS Stratum pool or local connector per session, CPU, GPU or combined operation, GPU listing and a live process log. It has no built-in pool, wallet, autostart or additional developer fee. It does not provide solo mining, node management or clock control.

## Ubuntu or Debian

1. Install the GUI dependencies with `sudo apt install python3-gi gir1.2-gtk-3.0`.
2. Download the [official Linux x86_64 archive](https://github.com/numen-network/numen-miner/releases/tag/v1.0.0). Compare its SHA-256 with the official release before extracting. Use the correct drivers for your GPU.
3. From this repository run `/usr/bin/python3 linux/pool.py` as your normal desktop user. Select the verified numen-miner executable. Both List GPUs and Start mining execute the selected file.
4. If direct access is unavailable, start a trusted encrypted connector on this machine and use its printed stratum+tcp://127.0.0.1:PORT URL instead. Remote plaintext connections are rejected. For direct access enter your pool's full stratum+ssl URL including port, your public Numen receiving address and a unique worker name. Only pools accepting ADDRESS.WORKER and password x are supported.
5. Select CPU (one thread by default), GPU or both. List GPUs to check device numbers. Separate multiple numbers with commas.
6. Choose Start mining. Check the log and pool dashboard for accepted shares. Stop mining before closing. Check that the miner process has exited after any unexpected GUI shutdown.

Mining uses power and produces heat. The GPU mode requests a 70 °C pause threshold from the CLI. Sensor availability depends on hardware and drivers. Monitor the machine yourself. Keep your log private as it may include your address.

## Offline checks

From this directory run `/usr/bin/python3 -B test_pool.py` under a display or xvfb-run. Tests use a fake process and synthetic address. Hardware, share acceptance and performance require separate testing.

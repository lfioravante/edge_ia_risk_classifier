# Dengue Vision Classifier (`edge_ia_risk_classifier`)

Classificador físico e multimodal de risco epidemiológico de proliferação do mosquito *Aedes aegypti* implantado na plataforma heterogênea **Arduino UNO Q**. O projeto foi desenvolvido no âmbito da disciplina **IESTI05 – Edge AI Engineering** (UNIFEI), integrando os requisitos das Aulas 25 (*Physical AI and Bridge RPC*) e 26 (*Physical AI Project*), baseadas no capítulo *GenAI Meets the Real World*.

A aplicação combina a captura de imagens em tempo real via câmera USB (480p), inferência local por um modelo de linguagem visual pequeno (`Qwen3.5-0.8B` com projetor `mmproj` via `llama-server`), painel web de monitoramento em Flask e atuação física imediata na matriz de LEDs $8 \times 13$ integrada à unidade microcontroladora.

---

## 1. Arquitetura Dual-Brain

O sistema divide o processamento entre os dois domínios computacionais da placa Arduino UNO Q, interligados pelo barramento RPC `Bridge`:

```mermaid
graph TD
    subgraph MCU [MCU: STM32U585 - Zephyr RTOS]
        DHT[DHT22 Opcional - Pino D2 3.3V] --> SK[sketch.ino: loop a cada 1s]
        SK -->|Bridge.call 'sync_state'| RPC[Barramento RPC Bridge]
        MAT[Matriz de LEDs 8x13 Integrada] <--|Arduino_LED_Matrix| SK
    end

    subgraph MPU [MPU: Qualcomm QRB2210 - Debian Linux]
        RPC <==>|Bridge.provide 'sync_state'| BR[bridge_service.py]
        CAM[Camera USB UVC 640x480] --> CS[camera.py: 480p / 224x168 VLM]
        CS --> CL[classifier.py: JSON + Regra de Coerencia]
        BR <--> ST[state.py: AppState Thread-Safe]
        CL <--> ST
        CL -->|POST /v1/chat/completions| SRV[llama-server systemd :8081]
        SRV -->|GGUF Q4_K_M + mmproj FP16| VLM[SLM Multimodal: Qwen3.5-0.8B]
        ST <--> FLK[web/routes.py: Flask :7000]
        CS --> FLK
    end

    EXT[Navegador / cURL na Rede Local] <-->|HTTP :7000| FLK
```

### Componentes Principais

1. **Unidade Microcontroladora (MCU – STM32U585 com Zephyr RTOS):** Executa o firmware `sketch/sketch.ino`. Sincroniza o estado operacional com a MPU a cada $1\text{ s}$ via `Bridge.call("sync_state", ...)` sem bloquear o laço principal e atualiza a matriz de LEDs $8 \times 13$ apenas quando ocorre mudança de estado.
2. **Unidade Microprocessadora (MPU – Qualcomm QRB2210 com Debian Linux):**
   * **Serviço `systemd` (`llama-server`):** Mantém o modelo multimodal `Qwen3.5-0.8B` carregado em segundo plano na porta `8081`, com inicialização automática no *boot* e recuperação automática em caso de falha.
   * **Aplicação Modular em Contêiner (`python/`):** Gerencia a câmera USB via OpenCV/V4L2, envia quadros ao `llama-server` resolvendo dinamicamente o gateway do host via `/proc/net/route`, expõe o painel web e a API REST na porta `7000` e responde às chamadas da `Bridge`.

---

## 2. Estrutura do Repositório

```text
edge_ia_risk_classifier/
├── app.yaml                        # Manifesto do Arduino App CLI (expoe porta 7000)
├── README.md                       # Documentacao do projeto
├── .gitignore                      # Regras de exclusao de arquivos temporarios e caches
├── python/
│   ├── main.py                     # Ponto de entrada e orquestracao das threads
│   ├── config.py                   # Parametros globais, prompt e resolucao do gateway
│   ├── state.py                    # Gerenciamento de estado compartilhado thread-safe
│   ├── camera.py                   # Captura UVC 480p e pausa automatica na inferencia
│   ├── classifier.py               # Cliente HTTP do llama-server e parser JSON hibrido
│   ├── bridge_service.py           # Camada RPC nao bloqueante (sync_state) com a MCU
│   ├── requirements.txt            # Dependencias Python (flask, requests)
│   └── web/
│       ├── __init__.py             # Fabrica da aplicacao Flask (create_app)
│       ├── routes.py               # Rotas REST e entrega de quadros /snapshot
│       ├── templates/
│       │   └── index.html          # Interface grafica do painel web
│       └── static/
│           ├── styles.css          # Estilizacao do painel de controle
│           └── app.js              # Polling de status, 480p e controles interativos
└── sketch/
    ├── sketch.ino                  # Firmware Zephyr RTOS para matriz 8x13 e Bridge RPC
    └── sketch.yaml                 # Perfil de compilacao (fqbn: arduino:zephyr:unoq)
```

---

## 3. Requisitos de Hardware e Software

### Hardware
* Placa **Arduino UNO Q** (STM32U585 + Qualcomm QRB2210) conectada à rede Wi-Fi local.
* Câmera USB compatível com **UVC** (Video4Linux2) conectada via adaptador/hub USB-C OTG.
* *(Opcional)* Sensor digital de temperatura e umidade **DHT22** ligado ao pino `D2` com resistor *pull-up* de $10\,\text{k}\Omega$ em **$3,3\text{ V}$**.
  * **Alerta de proteção:** A MCU opera exclusivamente em nível lógico de $3,3\text{ V}$. Alimentar ou sinalizar pinos em $5\text{ V}$ danifica permanentemente o microcontrolador. Por padrão, o suporte ao DHT22 inicia desativado (`#define USE_DHT22 0` em `sketch/sketch.ino`) para evitar bloqueio de interrupções da matriz de LEDs caso o sensor não esteja conectado.

### Software na MPU
* `llama.cpp` compilado em `/home/arduino/llama.cpp/build/bin/llama-server`.
* Pesos do modelo e projetor visual armazenados em `/home/arduino/workspace/models/`:
  * `qwen3.5-0.8b-q4_k_m.gguf`
  * `mmproj-0.8b-f16.gguf`
* Utilitário `arduino-app-cli` instalado na placa.

---

## 4. Configuração do Serviço `systemd` (`llama-server`)

Para garantir operação autônoma após reinicializações (*boot*), cria-se o arquivo `/etc/systemd/system/llama-server.service` na placa Arduino UNO Q:

```ini
[Unit]
Description=llama.cpp Optimized Multimodal HTTP server
After=network.target

[Service]
Type=simple
User=arduino
ExecStart=/home/arduino/llama.cpp/build/bin/llama-server \
  -m /home/arduino/workspace/models/qwen3.5-0.8b-q4_k_m.gguf \
  --mmproj /home/arduino/workspace/models/mmproj-0.8b-f16.gguf \
  --host 0.0.0.0 --port 8081 \
  -c 2048 -t 4 -tb 4 -np 1 \
  -b 512 -ub 256 \
  -fa on -ctk q8_0 -ctv q8_0 \
  --poll 0 \
  --reasoning off --reasoning-budget 0 \
  --alias qwen3.5-0.8b
Restart=on-failure
RestartSec=10
Nice=0

[Install]
WantedBy=multi-user.target
```

Habilitação e validação do serviço:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now llama-server
sudo systemctl status llama-server --no-pager
curl -s [http://127.0.0.1:8081/health](http://127.0.0.1:8081/health)
```

O endpoint `/health` deve retornar `{"status":"ok"}`. Após executar `sudo reboot`, o comando `sudo systemctl status llama-server --no-pager` confirma a persistência automática (`active (running)`).

---

## 5. Execução da Aplicação

1. Acesse a placa via SSH e navegue até o diretório do projeto:

```bash
cd ~/ArduinoApps/risk-classifier
```

2. Inicie a aplicação e acompanhe os registros de compilação, captura da câmera e inferência:

```bash
arduino-app-cli app start .
arduino-app-cli app logs . --follow
```

3. Abra o painel web em um navegador conectado à mesma rede local:

```text
http://<IP_DA_PLACA>:7000
```

*(Alternativamente, utilize `http://arduinoq.local:7000` ou crie um túnel SSH `ssh -N -L 0.0.0.0:7000:127.0.0.1:7000 arduino@<IP_DA_PLACA>` para acessar em `http://0.0.0.0:7000`).*

---

## 6. Semiótica da Matriz de LEDs $8 \times 13$

O retorno escalar da função `sync_state` controla os padrões visuais exibidos diretamente na matriz integrada da placa:

| Código RPC | Estado / Veredito | Ícone na Matriz $8 \times 13$ | Significado Operacional |
| :---: | :--- | :---: | :--- |
| `0.0` | Baixo Risco (`low`) | `✓` | Ambiente seco sem indícios visuais de criadouro |
| `1.0` | Médio Risco (`medium`) | `!` | Possível recipiente ou superfície propícia a acúmulo de água |
| `2.0` | Alto Risco (`high`) | `X` | Indício visual de água parada, piscina abandonada ou criadouro |
| `9.0` | Processando (*Thinking*) | `■ ■ ■` | Inferência multimodal em andamento no `llama-server` |
| `-1.0` | Erro | `?` | Falha na câmera, na comunicação HTTP ou no formato da resposta |

*(Para ativar o efeito piscante no ícone `X` em caso de alto risco, altere `#define BLINK_HIGH_RISK 0` para `1` em `sketch/sketch.ino`).*

---

## 7. Endpoints da API REST (Porta `7000`)

| Método | Rota | Descrição |
| :---: | :--- | :--- |
| `GET` | `/` | Serve o painel web interativo com visualização da câmera em 480p |
| `GET` | `/health` | Retorna estado da aplicação, URL do `llama-server`, índice da câmera e resolução |
| `GET` | `/api/status` | Retorna o último veredito epidemiológico, latência e estado `busy` |
| `POST` | `/api/continuous` | Ativa ou desativa a classificação contínua periódica (`{"enabled": true|false}`) |
| `GET` | `/snapshot` | Retorna o quadro JPEG mais recente capturado pela câmera USB em $640 \times 480$ |
| `POST` | `/classify-camera` | Dispara classificação imediata com o quadro atual da câmera |
| `POST` | `/classify` | Classifica uma imagem enviada externamente em Base64 (`image_base64`) |

### Exemplos de Teste via CLI (`curl`)

Verificação de saúde do serviço:

```bash
curl -s http://<IP_DA_PLACA>:7000/health | python3 -m json.tool
```

Disparo de classificação pela câmera com telemetria opcional:

```bash
curl -s -X POST http://<IP_DA_PLACA>:7000/classify-camera \
  -H "Content-Type: application/json" \
  -d '{"temp_c": 30.5, "humidity_pct": 82.0}' | python3 -m json.tool
```

---

## 8. Otimizações de Engenharia Aplicadas

* **Desacoplamento de resolução (480p vs. VLM):** A câmera USB e o painel web operam em $640 \times 480$ (480p), enquanto o quadro enviado ao codificador visual é redimensionado para $224 \times 168$ (múltiplos exatos de $28$ na proporção $4:3$, totalizando $48$ *tokens* visuais), preservando detalhes de piscinas e água parada sem provocar *timeout* na CPU Cortex-A53.
* **Pausa total da câmera durante a inferência:** Ao iniciar a classificação, `camera.py` libera o dispositivo V4L2 (`cap.release()`) e `app.js` interrompe o *polling* de `/snapshot`, dedicando $100\%$ da CPU ao `llama-server`.
* **Cadeia descritiva JSON com validação determinística:** O modelo descreve primeiro o campo `scene` e avalia `water_visible` antes de emitir `risk`, reduzindo falsos negativos em modelos *sub-1B*.
* **Sincronização não bloqueante com a MCU:** O ciclo de $1\text{ s}$ em `sync_state` elimina atrasos de atualização do hardware após comandos manuais pelo navegador e mantém o estado `■ ■ ■` sincronizado em tempo real.

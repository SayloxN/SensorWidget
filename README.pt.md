# SensorWidget

Um painel leve para o ambiente de trabalho do Windows que mostra as temperaturas, carga, consumo, RAM e ventoinhas do PC. Gratuito, open source e quase sem gastar CPU.

🇬🇧 [English version](README.md)

![SensorWidget](screenshots/widget.png)

![SensorWidget em carga](screenshots/widget-load.png)

## O que mostra

- **CPU** — temperatura (mostrador), carga, frequência, consumo
- **GPU** — temperatura (mostrador), carga, frequência, consumo, hotspot, VRAM usada
- Uso de **RAM**
- Temperatura da **motherboard**
- **Ventoinhas** — até 4, em RPM
- Gráfico de carga dos últimos 60 segundos (CPU e GPU)
- Hora, data e uptime
- Os mostradores ficam vermelhos acima dos 85 °C

O painel tem efeito de vidro (desfoque), pode ser arrastado para qualquer sítio do ecrã e lembra-se da posição e do tamanho.

## Duas versões

| Ficheiro | Precisa de | Notas |
|---|---|---|
| `sensor_widget.pyw` | Python + PySide6 | Versão principal. Efeito vidro, animações suaves, cantos redondos. |
| `sensor_widget_tk.pyw` | Só Python | Versão mais simples com tkinter (já vem com o Python). Não precisa de instalar nada extra. |

Usa a que preferires — as duas leem os mesmos dados.

## Como funciona

O widget não lê o hardware diretamente. Vai buscar os sensores ao **[LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor)** (gratuito e open source), através do servidor web dele em `http://localhost:8085/data.json`. Por isso o LibreHardwareMonitor tem de estar aberto em segundo plano.

---

## Instalação

### 1. Instalar o Python

Descarrega o Python 3 em [python.org](https://www.python.org/downloads/windows/).
Durante a instalação, marca **"Add python.exe to PATH"**.

### 2. Instalar o LibreHardwareMonitor

Descarrega da [página de releases](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases) e extrai para uma pasta, ou instala pelo terminal:

```powershell
winget install --id LibreHardwareMonitor.LibreHardwareMonitor -e
```

### 3. Configurar o LibreHardwareMonitor

1. Abre o **LibreHardwareMonitor como administrador** (botão direito → *Executar como administrador*). Sem admin não consegue ler a maior parte dos sensores.
2. Se pedir para instalar o driver **PawnIO**, aceita — é preciso para os sensores do CPU e da motherboard.
3. No menu **Options**, liga:
   - **Start Minimized**
   - **Minimize To Tray**
   - **Run On Windows Startup**
4. Vai a **Options → Remote Web Server → Run**.

Para confirmar que está a funcionar, abre <http://localhost:8085/data.json> no browser. Deve aparecer uma página cheia de dados dos sensores.

### 4. Descarregar o SensorWidget

Carrega em **Code → Download ZIP** no topo desta página e extrai, ou:

```powershell
git clone https://github.com/SayloxN/SensorWidget.git
```

### 5. Instalar o PySide6 (só para a versão principal)

Abre um terminal na pasta do SensorWidget e corre:

```powershell
pip install -r requirements.txt
```

Salta este passo se só fores usar o `sensor_widget_tk.pyw`.

### 6. Abrir

Duplo clique no `sensor_widget.pyw` (ou `sensor_widget_tk.pyw`).

Os ficheiros `.pyw` abrem sem janela de consola. Se o duplo clique não fizer nada, corre pelo terminal:

```powershell
pythonw sensor_widget.pyw
```

Se o LibreHardwareMonitor não estiver aberto, o painel mostra **"LHM offline"** e passados uns segundos tenta abri-lo sozinho (vai pedir permissão de administrador).

### 7. Arrancar com o Windows (opcional)

1. Carrega **Win + R**, escreve `shell:startup` e Enter. Abre uma pasta.
2. Noutra janela, botão direito no `sensor_widget.pyw` → **Mostrar mais opções → Criar atalho**.
3. Move esse atalho para a pasta do Arranque.

---

## Como usar

- **Botão esquerdo + arrastar** — move o painel. A posição fica guardada.
- **Botão direito** — menu:
  - *Sempre por cima*
  - *Tamanho* (60%, 75%, 100%, 125%)
  - *Fechar*

As definições ficam guardadas no `widget_config.json`, ao lado do script (criado automaticamente).

## Personalizar

Abre o ficheiro `.pyw` em qualquer editor de texto. Tudo o que interessa mudar está no bloco `CONFIG` no topo:

```python
POLL_S = 1.0                 # de quanto em quanto tempo lê os sensores (segundos)
TEMP_MAX = 100               # máximo dos mostradores de temperatura
BLUR = True                  # efeito vidro atrás do painel
GLASS_ALPHA = 150            # 0-255, quão escuro é o vidro
FAN_NAMES = {"Fan #1": "CPU", "Fan #5": "CPU OPT"}   # renomear ventoinhas
HIDE_EMPTY_MB_FANS = True    # esconde headers da motherboard a 0 RPM
```

**Renomear ventoinhas:** abre <http://localhost:8085/data.json> (ou a janela do LibreHardwareMonitor), vê os nomes que a tua motherboard dá às ventoinhas (`Fan #1`, `Fan #2`, ...) e acrescenta-os ao `FAN_NAMES`.

As cores (`C1`, `C2`, `C3`, `HOT`) e a fonte estão no mesmo bloco.

## Limitações

- **Só Windows** (usa APIs do Windows para o efeito vidro e o uptime).
- **Os dados da GPU só são lidos de placas NVIDIA.** GPUs AMD e Intel aparecem como `--`. Trocar `"gpu-nvidia"` por `"gpu-amd"` na função `parse()` deve funcionar para AMD (não testado).
- Mostra até 4 ventoinhas.
- Os nomes dos sensores mudam de motherboard para motherboard. Se alguma coisa aparecer como `--`, vê o nome no LibreHardwareMonitor e ajusta o `parse()`.

## Problemas comuns

| Problema | Solução |
|---|---|
| "LHM offline" | O LibreHardwareMonitor não está aberto ou o servidor web está desligado. Abre como admin e liga *Options → Remote Web Server → Run*. |
| Temperatura do CPU `--` | O LibreHardwareMonitor não está a correr como admin, ou o PawnIO não está instalado. |
| Duplo clique não faz nada | O Python não está no PATH ou falta o PySide6. Corre `python sensor_widget.pyw` no terminal para veres o erro. |
| O painel ficou fora do ecrã | Apaga o `widget_config.json` e abre outra vez. |
| A porta 8085 está ocupada | Muda a porta no LibreHardwareMonitor e no `LHM_URL` no topo do script. |

## Licença

[MIT](LICENSE) — livre para usar, alterar e partilhar.

Dados dos sensores pelo [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor).

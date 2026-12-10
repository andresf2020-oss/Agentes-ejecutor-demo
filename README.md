# Ejecutor de señales demo (cTrader, solo cuenta DEMO)

- `ordenes/ordenes_demo.json`: órdenes del día; las sube la nube de los agentes lun-vie 5:41 PM Bogotá.
- `.github/workflows/ejecutar.yml`: al llegar las órdenes espera a las 6:05 PM y abre en la demo de cTrader con stop y
  objetivo; a las 6:20 AM reintenta las que estaban lejos y actualiza las posiciones.
- `resultados/ejecutadas.csv` (qué hizo) y `resultados/posiciones.csv` (posiciones abiertas, a mano o del ejecutor).
- Llaves: secretos del repositorio + `tokens.enc` (cifrado, se renueva solo). Nunca se conecta al servidor real.

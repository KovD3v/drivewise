import type { ModelAnalysisResponse } from '@/api/drivewise'

type ResultCode =
  | ModelAnalysisResponse['red_flags'][number]
  | ModelAnalysisResponse['checklist'][number]
  | ModelAnalysisResponse['warnings'][number]
  | ModelAnalysisResponse['missing_data'][number]

const resultLabels: Record<ResultCode, string> = {
  asking_price_above_reference: 'Prezzo sopra il riferimento',
  high_mileage_for_age: 'Chilometraggio elevato per l’età',
  verify_service_history: 'Verifica lo storico della manutenzione',
  inspect_brakes_and_tires: 'Controlla freni e pneumatici',
  confirm_no_warning_lights: 'Verifica che non ci siano spie accese',
  check_battery_health_report: 'Verifica il report sullo stato della batteria',
  check_hybrid_system_diagnostics: 'Controlla la diagnostica del sistema ibrido',
  test_transmission_shift_quality: 'Prova la qualità delle cambiate',
  negotiate_against_reference_price: 'Negozia usando il prezzo di riferimento',
  vehicle_resolution_no_match: 'Nessun veicolo corrispondente',
  vehicle_resolution_ambiguous: 'Identificazione del veicolo ambigua',
  resolved_vehicle_not_found: 'Veicolo non trovato nel catalogo',
  requested_spec_not_found: 'Versione richiesta non trovata',
  resolved_spec_missing: 'Versione del veicolo non disponibile',
  asking_price_above_market_reference: 'Prezzo richiesto sopra il riferimento',
  asking_price_below_market_reference: 'Prezzo richiesto sotto il riferimento',
  resolved_vehicle: 'Identificazione del veicolo',
  resolved_spec: 'Versione del veicolo',
  asking_price_eur: 'Prezzo richiesto',
  current_km: 'Chilometraggio attuale',
  market_reference_price_eur: 'Prezzo di riferimento di mercato',
  maintenance_inputs: 'Dati per stimare la manutenzione',
  energy_consumption: 'Consumi del veicolo',
}

export function formatResultLabel(code: ResultCode) {
  return resultLabels[code]
}

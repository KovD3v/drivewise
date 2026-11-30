/** Italian labels for the codes returned by POST /advisor/model-analysis. */
const resultLabels: Record<string, string> = {
  asking_price_eur: 'Prezzo richiesto',
  current_km: 'Chilometraggio attuale',
  above_range: 'Sopra la fascia di mercato',
  asking_price_above_market_reference: 'Prezzo richiesto sopra il riferimento',
  asking_price_above_reference: 'Prezzo sopra il riferimento',
  asking_price_below_market_reference: 'Prezzo richiesto sotto il riferimento',
  below_range: 'Sotto la fascia di mercato',
  check_battery_health_report: 'Verifica il report sullo stato della batteria',
  check_hybrid_system_diagnostics: 'Controlla la diagnostica del sistema ibrido',
  compare_alternatives: 'Confronta alternative',
  completed: 'Completata',
  confirm_no_warning_lights: 'Verifica che non ci siano spie accese',
  generate_report: 'Genera report',
  high_mileage_for_age: 'Chilometraggio elevato per l’età',
  in_range: 'In linea con il mercato',
  inspect_brakes_and_tires: 'Controlla freni e pneumatici',
  interesting_with_checks: 'Interessante, con verifiche consigliate',
  low_confidence: 'Bassa affidabilità',
  modify_parameters: 'Modifica parametri',
  needs_input: 'Servono altri dati',
  negotiate_against_reference_price: 'Negozia usando il prezzo di riferimento',
  not_enough_data: 'Dati insufficienti',
  open_checklist: 'Apri checklist',
  requested_spec_not_found: 'Versione richiesta non trovata',
  resolved_spec: 'Versione del veicolo',
  resolved_spec_missing: 'Versione del veicolo non disponibile',
  risky_at_price: 'Rischiosa al prezzo richiesto',
  test_transmission_shift_quality: 'Prova la qualità delle cambiate',
  unknown: 'Non disponibile',
  verify_service_history: 'Verifica lo storico della manutenzione',
  vehicle_resolution_ambiguous: 'Identificazione del veicolo ambigua',
  vehicle_resolution_no_match: 'Nessun veicolo corrispondente',
}

export function formatResultLabel(value: string) {
  return resultLabels[value] ?? value.replaceAll('_', ' ')
}

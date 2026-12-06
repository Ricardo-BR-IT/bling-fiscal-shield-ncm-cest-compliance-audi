import pytest
from decimal import Decimal
from handler import execute_action, handle_webhook, calculate_margin_waterfall

def test_validate_fiscal_classification_success():
    """Test primary action with valid interstate payload."""
    payload = {
        "ncm_code": "8517.12.31",
        "cest_code": "21.054.00",
        "uf_origem": "SP",
        "uf_destino": "RJ",
        "is_simples_nacional": True
    }
    ctx = {"tenant_id": "test_tenant"}
    result = execute_action("validate_fiscal_classification", payload, ctx)
    
    assert result["status"] == "compliant"
    assert result["risk_score"] == 0.7
    assert result["validation_details"]["ncm_format"] is True
    assert result["validation_details"]["cest_format"] is True
    assert "timestamp" in result

def test_secondary_actions_edge_cases():
    """Test sync and audit report actions with B2B edge cases."""
    # Sync without token (Offline mode)
    sync_res = execute_action("sync_tax_metadata_update", {}, {})
    assert sync_res["synced"] is False
    assert "Offline mode" in sync_res["message"]
    
    # Sync with token
    sync_res_auth = execute_action("sync_tax_metadata_update", {}, {"access_token": "secret"})
    assert sync_res_auth["synced"] is True
    
    # Audit report
    audit_res = execute_action("generate_compliance_audit_report", {}, {})
    assert len(audit_res["report_id"]) == 12
    assert audit_res["compliance_index"] == 0.98

def test_handle_webhook_integration():
    """Test webhook processing for supported event types."""
    payload = {
        "ncm": "1234.56.78",
        "cest": "12.345.67",
        "is_simples_nacional": False,
        "uf_origem": "SP",
        "uf_destino": "SP"
    }
    result = handle_webhook("order.created", payload, {"access_token": "valid"})
    
    assert result["handled"] is True
    assert result["event_type"] == "order.created"
    assert result["action_result"]["status"] == "compliant"
    assert "processed_at" in result

def test_boundary_and_invalid_values():
    """Test resilience against invalid formats and boundary risk scores."""
    # Invalid formats
    bad_payload = {
        "ncm_code": "INVALID",
        "cest_code": "00.000",
        "is_simples_nacional": False,
        "uf_origem": "SP",
        "uf_destino": "RJ"
    }
    res = execute_action("validate_fiscal_classification", bad_payload, {})
    assert res["status"] == "attention_required"
    assert res["validation_details"]["ncm_format"] is False
    
    # Unsupported action
    with pytest.raises(ValueError, match="Unsupported action"):
        execute_action("unknown_action", {}, {})
        
    # Unsupported webhook
    webhook_res = handle_webhook("invalid.event", {}, {})
    assert webhook_res["handled"] is False
    assert webhook_res["reason"] == "unsupported_event"

def test_margin_waterfall_calculations():
    """Test financial calculation logic."""
    sale_price = Decimal("100.00")
    fee = Decimal("10.00")
    tax = Decimal("0.15") # 15%
    
    result = calculate_margin_waterfall(sale_price, fee, tax)
    
    assert result["gross_revenue"] == Decimal("100.00")
    assert result["tax_deduction"] == Decimal("15.00")
    assert result["net_margin"] == Decimal("75.00")
    assert result["margin_percentage"] == Decimal("75.00")

def test_risk_score_boundary():
    """Verify risk score calculation logic."""
    # Non-simples + interstate = 0.7 + 0.3 = 1.0
    payload = {
        "ncm_code": "1234.56.78",
        "cest_code": "12.345.67",
        "is_simples_nacional": False,
        "uf_origem": "SP",
        "uf_destino": "RJ"
    }
    res = execute_action("validate_fiscal_classification", payload, {})
    assert res["risk_score"] == 1.0
    assert res["status"] == "attention_required" # risk > 0.7 triggers attention
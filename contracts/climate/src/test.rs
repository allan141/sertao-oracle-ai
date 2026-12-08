extern crate std;

use super::*;
use soroban_sdk::testutils::{
    Address as _, EnvTestConfig, Events as _, Ledger as _, MockAuth, MockAuthInvoke,
};
use soroban_sdk::{Event, Executable, IntoVal, Val, Vec};

struct Fixture {
    env: Env,
    contract: Address,
    admin: Address,
    operators: Operators,
}

impl Fixture {
    fn new(wasm: Option<&[u8]>) -> Self {
        let env = Env::new_with_config(EnvTestConfig {
            capture_snapshot_at_drop: false,
        });
        env.ledger().set_timestamp(100 * SECONDS_PER_DAY);
        let admin = Address::generate(&env);
        let operators = Operators {
            climate: Address::generate(&env),
            benefits: Address::generate(&env),
        };
        // Registration calls the constructor below the host deployment invocation.
        env.mock_all_auths_allowing_non_root_auth();
        let args = (admin.clone(), operators.clone());
        let contract = match wasm {
            Some(wasm) => env.register(wasm, args),
            None => env.register(ClimateContract, args),
        };
        env.set_auths(&[]);
        Self {
            env,
            contract,
            admin,
            operators,
        }
    }

    fn client(&self) -> ClimateContractClient<'_> {
        ClimateContractClient::new(&self.env, &self.contract)
    }

    fn authorize(&self, signer: &Address, function: &str, args: Vec<Val>) {
        self.env.mock_auths(&[MockAuth {
            address: signer,
            invoke: &MockAuthInvoke {
                contract: &self.contract,
                fn_name: function,
                args,
                sub_invokes: &[],
            },
        }]);
    }

    fn indicator_key(&self) -> IndicatorKey {
        IndicatorKey {
            region_id: 5,
            period: Period {
                start_day: 70,
                end_day: 100,
            },
        }
    }

    fn indicator(&self) -> Indicator {
        Indicator {
            rain_centi_mm: 1_025,
            dry_days: 12,
            risk: DroughtRisk::High,
            policy_version: 1,
            evidence_ref: BytesN::from_array(&self.env, &[7; 32]),
        }
    }

    fn benefit_key(&self) -> BenefitKey {
        BenefitKey {
            beneficiary_id: BytesN::from_array(&self.env, &[8; 32]),
            period: self.indicator_key().period,
        }
    }

    fn authorize_indicator(&self, key: &IndicatorKey, indicator: &Indicator) {
        self.authorize(
            &self.operators.climate,
            "record_indicator",
            (key, indicator).into_val(&self.env),
        );
    }

    fn authorize_benefit(&self, key: &BenefitKey, region: u32, amount: i128) {
        self.authorize(
            &self.operators.benefits,
            "record_benefit",
            (key, region, amount).into_val(&self.env),
        );
    }

    fn record_indicator(&self) {
        let key = self.indicator_key();
        let indicator = self.indicator();
        self.authorize_indicator(&key, &indicator);
        self.client().record_indicator(&key, &indicator);
    }

    fn record_benefit(&self) {
        let key = self.benefit_key();
        self.authorize_benefit(&key, 5, 250);
        self.client().record_benefit(&key, &5, &250);
    }
}

#[test]
fn initializes_roles_and_version() {
    let f = Fixture::new(None);
    assert_eq!(f.client().get_admin(), f.admin);
    assert_eq!(f.client().get_operators(), f.operators);
    assert_eq!(f.client().version(), 2);
    assert_eq!(
        f.client().get_contract_info(),
        ContractInfo {
            version: 2,
            admin: f.admin,
            operators: f.operators,
        }
    );
}

#[test]
fn rejects_reinitialization() {
    let f = Fixture::new(None);
    let replacement = Address::generate(&f.env);
    let invocation = f.env.try_invoke_contract::<(), Error>(
        &f.contract,
        &soroban_sdk::Symbol::new(&f.env, "__constructor"),
        (&replacement, &f.operators).into_val(&f.env),
    );
    assert!(matches!(invocation, Err(Err(_))));
    let result = f.env.as_contract(&f.contract, || {
        ClimateContract::__constructor(f.env.clone(), replacement, f.operators.clone())
    });
    assert_eq!(result, Err(Error::AlreadyInitialized));
    assert_eq!(f.client().get_admin(), f.admin);
}

#[test]
fn records_and_reads_an_indicator_with_climate_operator_auth() {
    let f = Fixture::new(None);
    assert_eq!(f.client().get_indicator(&f.indicator_key()), None);
    f.record_indicator();
    assert_eq!(
        f.client().get_indicator(&f.indicator_key()),
        Some(f.indicator())
    );
}

#[test]
fn rejects_indicator_authorized_by_benefits_operator() {
    let f = Fixture::new(None);
    let key = f.indicator_key();
    let indicator = f.indicator();
    f.authorize(
        &f.operators.benefits,
        "record_indicator",
        (&key, &indicator).into_val(&f.env),
    );
    assert!(matches!(
        f.client().try_record_indicator(&key, &indicator),
        Err(Err(_))
    ));
    assert_eq!(f.client().get_indicator(&key), None);
}

#[test]
fn rejects_invalid_periods_and_region() {
    let f = Fixture::new(None);
    let indicator = f.indicator();
    for (start_day, end_day, current_day) in
        [(90, 90, 100), (91, 90, 100), (70, 101, 100), (0, 367, 400)]
    {
        f.env.ledger().set_timestamp(current_day * SECONDS_PER_DAY);
        let key = IndicatorKey {
            region_id: 5,
            period: Period { start_day, end_day },
        };
        f.authorize_indicator(&key, &indicator);
        assert_eq!(
            f.client().try_record_indicator(&key, &indicator),
            Err(Ok(Error::InvalidPeriod))
        );
    }
    let key = IndicatorKey {
        region_id: 0,
        ..f.indicator_key()
    };
    f.authorize_indicator(&key, &indicator);
    assert_eq!(
        f.client().try_record_indicator(&key, &indicator),
        Err(Ok(Error::InvalidRegion))
    );
}

#[test]
fn rejects_invalid_indicator_fields() {
    let f = Fixture::new(None);
    let key = f.indicator_key();
    for invalid in [
        Indicator {
            rain_centi_mm: MAX_RAIN_CENTI_MM + 1,
            ..f.indicator()
        },
        Indicator {
            dry_days: 31,
            ..f.indicator()
        },
        Indicator {
            policy_version: 0,
            ..f.indicator()
        },
        Indicator {
            evidence_ref: BytesN::from_array(&f.env, &[0; 32]),
            ..f.indicator()
        },
    ] {
        f.authorize_indicator(&key, &invalid);
        assert_eq!(
            f.client().try_record_indicator(&key, &invalid),
            Err(Ok(Error::InvalidIndicator))
        );
    }
    assert_eq!(f.client().get_indicator(&key), None);
}

#[test]
fn refuses_indicator_replays_and_corrections() {
    let f = Fixture::new(None);
    f.record_indicator();
    let key = f.indicator_key();
    for indicator in [
        f.indicator(),
        Indicator {
            policy_version: 2,
            ..f.indicator()
        },
    ] {
        f.authorize_indicator(&key, &indicator);
        assert_eq!(
            f.client().try_record_indicator(&key, &indicator),
            Err(Ok(Error::IndicatorExists))
        );
    }
    assert_eq!(f.client().get_indicator(&key), Some(f.indicator()));
}

#[test]
fn grants_and_reads_an_accounting_benefit() {
    let f = Fixture::new(None);
    let key = f.benefit_key();
    assert_eq!(f.client().get_benefit(&key), None);
    f.record_indicator();
    f.record_benefit();
    assert_eq!(
        f.client().get_benefit(&key),
        Some(Benefit {
            region_id: 5,
            amount: 250,
            policy_version: 1
        })
    );
}

#[test]
fn requires_a_matching_indicator_for_benefits() {
    let f = Fixture::new(None);
    let key = f.benefit_key();
    f.authorize_benefit(&key, 5, 250);
    assert_eq!(
        f.client().try_record_benefit(&key, &5, &250),
        Err(Ok(Error::IndicatorMissing))
    );
    assert_eq!(f.client().get_benefit(&key), None);
}

#[test]
fn rejects_benefit_authorized_by_climate_operator() {
    let f = Fixture::new(None);
    f.record_indicator();
    let key = f.benefit_key();
    f.authorize(
        &f.operators.climate,
        "record_benefit",
        (&key, 5_u32, 250_i128).into_val(&f.env),
    );
    assert!(matches!(
        f.client().try_record_benefit(&key, &5, &250),
        Err(Err(_))
    ));
    assert_eq!(f.client().get_benefit(&key), None);
}

#[test]
fn rejects_invalid_benefit_amounts_and_zero_beneficiary() {
    let f = Fixture::new(None);
    f.record_indicator();
    let key = f.benefit_key();
    for amount in [i128::MIN, -1, 0, MAX_BENEFIT_UNITS + 1, i128::MAX] {
        f.authorize_benefit(&key, 5, amount);
        assert_eq!(
            f.client().try_record_benefit(&key, &5, &amount),
            Err(Ok(Error::InvalidAmount))
        );
    }
    assert_eq!(f.client().get_benefit(&key), None);
    let empty = BenefitKey {
        beneficiary_id: BytesN::from_array(&f.env, &[0; 32]),
        ..key
    };
    f.authorize_benefit(&empty, 5, 10);
    assert_eq!(
        f.client().try_record_benefit(&empty, &5, &10),
        Err(Ok(Error::InvalidBeneficiary))
    );
}

#[test]
fn blocks_duplicate_business_keys_across_regions_and_policy_versions() {
    let f = Fixture::new(None);
    f.record_indicator();
    f.record_benefit();
    let other_key = IndicatorKey {
        region_id: 6,
        ..f.indicator_key()
    };
    let other_indicator = Indicator {
        policy_version: 2,
        ..f.indicator()
    };
    f.authorize_indicator(&other_key, &other_indicator);
    f.client().record_indicator(&other_key, &other_indicator);

    let key = f.benefit_key();
    for (region, amount) in [(5, 250), (6, 300)] {
        f.authorize_benefit(&key, region, amount);
        assert_eq!(
            f.client().try_record_benefit(&key, &region, &amount),
            Err(Ok(Error::BenefitExists))
        );
    }
    assert_eq!(
        f.client().get_benefit(&key),
        Some(Benefit {
            region_id: 5,
            amount: 250,
            policy_version: 1
        })
    );

    let other_recipient = BenefitKey {
        beneficiary_id: BytesN::from_array(&f.env, &[9; 32]),
        ..key
    };
    f.authorize_benefit(&other_recipient, 6, MAX_BENEFIT_UNITS);
    f.client()
        .record_benefit(&other_recipient, &6, &MAX_BENEFIT_UNITS);
    assert_eq!(
        f.client()
            .get_benefit(&other_recipient)
            .unwrap()
            .policy_version,
        2
    );
}

#[test]
fn only_admin_can_rotate_distinct_operators() {
    let f = Fixture::new(None);
    let rotate = Operators {
        climate: Address::generate(&f.env),
        benefits: f.operators.benefits.clone(),
    };
    f.authorize(
        &f.operators.climate,
        "set_operators",
        (&rotate,).into_val(&f.env),
    );
    assert!(matches!(f.client().try_set_operators(&rotate), Err(Err(_))));
    assert_eq!(f.client().get_operators(), f.operators);

    let invalid = Operators {
        climate: f.admin.clone(),
        benefits: f.operators.benefits.clone(),
    };
    f.authorize(&f.admin, "set_operators", (&invalid,).into_val(&f.env));
    assert_eq!(
        f.client().try_set_operators(&invalid),
        Err(Ok(Error::InvalidOperators))
    );
    f.authorize(&f.admin, "set_operators", (&rotate,).into_val(&f.env));
    f.client().set_operators(&rotate);
    assert_eq!(f.client().get_operators(), rotate);

    let key = f.indicator_key();
    let indicator = f.indicator();
    f.authorize_indicator(&key, &indicator);
    assert!(matches!(
        f.client().try_record_indicator(&key, &indicator),
        Err(Err(_))
    ));
    f.authorize(
        &rotate.climate,
        "record_indicator",
        (&key, &indicator).into_val(&f.env),
    );
    f.client().record_indicator(&key, &indicator);
}

#[test]
fn rejects_an_upgrade_without_admin_auth() {
    let f = Fixture::new(None);
    let hash = BytesN::from_array(&f.env, &[0; 32]);
    f.authorize(&f.operators.climate, "upgrade", (&hash,).into_val(&f.env));
    assert!(matches!(f.client().try_upgrade(&hash), Err(Err(_))));
}

#[test]
fn admin_can_reach_upgrade_hash_validation() {
    let f = Fixture::new(None);
    let hash = BytesN::from_array(&f.env, &[0; 32]);
    f.authorize(&f.admin, "upgrade", (&hash,).into_val(&f.env));
    assert_eq!(
        f.client().try_upgrade(&hash),
        Err(Ok(Error::InvalidWasmHash))
    );
}

#[test]
fn publishes_operator_indicator_and_benefit_events() {
    let f = Fixture::new(None);
    let operators_set = OperatorsSet {
        operators: f.operators.clone(),
    };
    assert_eq!(
        f.env
            .events()
            .all()
            .filter_by_contract(&f.contract)
            .events(),
        &[operators_set.to_xdr(&f.env, &f.contract)]
    );

    f.record_indicator();
    let indicator_recorded = IndicatorRecorded {
        region_id: 5,
        period: f.indicator_key().period,
        indicator: f.indicator(),
    };
    assert_eq!(
        f.env
            .events()
            .all()
            .filter_by_contract(&f.contract)
            .events(),
        &[indicator_recorded.to_xdr(&f.env, &f.contract)]
    );

    f.record_benefit();
    let benefit_recorded = BenefitRecorded {
        region_id: 5,
        key: f.benefit_key(),
        benefit: Benefit {
            region_id: 5,
            amount: 250,
            policy_version: 1,
        },
    };
    assert_eq!(
        f.env
            .events()
            .all()
            .filter_by_contract(&f.contract)
            .events(),
        &[benefit_recorded.to_xdr(&f.env, &f.contract)]
    );

    let key = f.benefit_key();
    f.authorize_benefit(&key, 5, 250);
    assert_eq!(
        f.client().try_record_benefit(&key, &5, &250),
        Err(Ok(Error::BenefitExists))
    );
    assert!(f
        .env
        .events()
        .all()
        .filter_by_contract(&f.contract)
        .events()
        .is_empty());
}

#[test]
#[ignore = "requires two compiled WASM variants; see docs/climate-contract.md"]
fn upgrades_compiled_wasm_locally_and_preserves_records() {
    let wasm_path = std::env::var_os("CLIMATE_V1_WASM").expect("CLIMATE_V1_WASM is required");
    let replacement_path =
        std::env::var_os("CLIMATE_V2_WASM").expect("CLIMATE_V2_WASM is required");
    let wasm = std::fs::read(wasm_path).expect("cannot read contract WASM");
    let replacement = std::fs::read(replacement_path).expect("cannot read replacement WASM");
    let f = Fixture::new(Some(wasm.as_slice()));
    assert_eq!(f.client().version(), 1);
    f.record_indicator();
    f.record_benefit();
    let key = f.benefit_key();
    let before = f.client().get_benefit(&key).unwrap();
    assert_eq!(before.amount, 250);

    let old_hash = f.env.deployer().upload_contract_wasm(wasm.as_slice());
    let new_wasm_hash = f
        .env
        .deployer()
        .upload_contract_wasm(replacement.as_slice());
    assert_ne!(old_hash, new_wasm_hash);
    assert!(matches!(f.contract.executable(), Some(Executable::Wasm(hash)) if hash == old_hash));

    f.authorize(
        &f.operators.climate,
        "upgrade",
        (&new_wasm_hash,).into_val(&f.env),
    );
    assert!(matches!(
        f.client().try_upgrade(&new_wasm_hash),
        Err(Err(_))
    ));
    assert!(matches!(f.contract.executable(), Some(Executable::Wasm(hash)) if hash == old_hash));
    f.authorize(&f.admin, "upgrade", (&new_wasm_hash,).into_val(&f.env));
    f.client().upgrade(&new_wasm_hash);
    let event = UpgradeAuthorized {
        new_wasm_hash: new_wasm_hash.clone(),
    }
    .to_xdr(&f.env, &f.contract);
    assert!(f
        .env
        .events()
        .all()
        .filter_by_contract(&f.contract)
        .events()
        .contains(&event));
    assert!(
        matches!(f.contract.executable(), Some(Executable::Wasm(hash)) if hash == new_wasm_hash)
    );

    assert_eq!(f.client().version(), 2);
    assert_eq!(f.client().get_admin(), f.admin);
    assert_eq!(f.client().get_operators(), f.operators);
    assert_eq!(
        f.client().get_contract_info(),
        ContractInfo {
            version: 2,
            admin: f.admin.clone(),
            operators: f.operators.clone(),
        }
    );
    assert_eq!(
        f.client().get_indicator(&f.indicator_key()),
        Some(f.indicator())
    );
    assert_eq!(f.client().get_benefit(&key), Some(before));
    let indicator_key = f.indicator_key();
    let indicator = f.indicator();
    f.authorize_indicator(&indicator_key, &indicator);
    assert_eq!(
        f.client().try_record_indicator(&indicator_key, &indicator),
        Err(Ok(Error::IndicatorExists))
    );
    f.authorize_benefit(&key, 5, 250);
    assert_eq!(
        f.client().try_record_benefit(&key, &5, &250),
        Err(Ok(Error::BenefitExists))
    );

    f.authorize(
        &f.operators.climate,
        "record_benefit",
        (&key, 5u32, 250i128).into_val(&f.env),
    );
    assert!(matches!(
        f.client().try_record_benefit(&key, &5, &250),
        Err(Err(_))
    ));
}

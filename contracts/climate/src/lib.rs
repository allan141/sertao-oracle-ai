#![no_std]

use soroban_sdk::{
    contract, contracterror, contractevent, contractimpl, contracttype, Address, BytesN, Env,
};

const VERSION: u32 = 2;
const SECONDS_PER_DAY: u64 = 86_400;
const MAX_PERIOD_DAYS: u32 = 366;
const MAX_RAIN_CENTI_MM: u32 = 1_000_000;
const MAX_BENEFIT_UNITS: i128 = 1_000_000;

#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Operators {
    pub climate: Address,
    pub benefits: Address,
}

#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct ContractInfo {
    pub version: u32,
    pub admin: Address,
    pub operators: Operators,
}

#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Period {
    pub start_day: u32,
    pub end_day: u32,
}

#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct IndicatorKey {
    pub region_id: u32,
    pub period: Period,
}

#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub enum DroughtRisk {
    Low,
    Moderate,
    High,
    Severe,
}

#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Indicator {
    pub rain_centi_mm: u32,
    pub dry_days: u32,
    pub risk: DroughtRisk,
    pub policy_version: u32,
    pub evidence_ref: BytesN<32>,
}

#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct BenefitKey {
    pub beneficiary_id: BytesN<32>,
    pub period: Period,
}

#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Benefit {
    pub region_id: u32,
    pub amount: i128,
    pub policy_version: u32,
}

#[contracttype]
enum DataKey {
    Admin,
    Operators,
    Indicator(IndicatorKey),
    Benefit(BenefitKey),
}

#[contracterror]
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[repr(u32)]
pub enum Error {
    AlreadyInitialized = 1,
    MissingConfiguration = 2,
    InvalidOperators = 3,
    InvalidRegion = 4,
    InvalidPeriod = 5,
    InvalidIndicator = 6,
    IndicatorExists = 7,
    InvalidBeneficiary = 8,
    InvalidAmount = 9,
    IndicatorMissing = 10,
    BenefitExists = 11,
    InvalidWasmHash = 12,
}

#[contractevent(topics = ["operators_set"])]
pub struct OperatorsSet {
    pub operators: Operators,
}

#[contractevent(topics = ["indicator_recorded"])]
pub struct IndicatorRecorded {
    #[topic]
    pub region_id: u32,
    pub period: Period,
    pub indicator: Indicator,
}

#[contractevent(topics = ["benefit_recorded"])]
pub struct BenefitRecorded {
    #[topic]
    pub region_id: u32,
    pub key: BenefitKey,
    pub benefit: Benefit,
}

#[contractevent(topics = ["upgrade_authorized"])]
pub struct UpgradeAuthorized {
    pub new_wasm_hash: BytesN<32>,
}

#[contract]
pub struct ClimateContract;

#[contractimpl]
impl ClimateContract {
    pub fn __constructor(env: Env, admin: Address, operators: Operators) -> Result<(), Error> {
        let storage = env.storage().instance();
        if storage.has(&DataKey::Admin) {
            return Err(Error::AlreadyInitialized);
        }
        admin.require_auth();
        validate_operators(&admin, &operators)?;
        storage.set(&DataKey::Admin, &admin);
        store_operators(&env, operators);
        Ok(())
    }

    pub fn version() -> u32 {
        VERSION
    }

    pub fn get_admin(env: Env) -> Result<Address, Error> {
        env.storage()
            .instance()
            .get(&DataKey::Admin)
            .ok_or(Error::MissingConfiguration)
    }

    pub fn get_operators(env: Env) -> Result<Operators, Error> {
        env.storage()
            .instance()
            .get(&DataKey::Operators)
            .ok_or(Error::MissingConfiguration)
    }

    pub fn get_contract_info(env: Env) -> Result<ContractInfo, Error> {
        Ok(ContractInfo {
            version: VERSION,
            admin: Self::get_admin(env.clone())?,
            operators: Self::get_operators(env)?,
        })
    }

    pub fn set_operators(env: Env, operators: Operators) -> Result<(), Error> {
        let admin = Self::get_admin(env.clone())?;
        admin.require_auth();
        validate_operators(&admin, &operators)?;
        store_operators(&env, operators);
        Ok(())
    }

    pub fn record_indicator(
        env: Env,
        key: IndicatorKey,
        indicator: Indicator,
    ) -> Result<(), Error> {
        Self::get_operators(env.clone())?.climate.require_auth();
        validate_region(key.region_id)?;
        let period_days = validate_period(&env, &key.period)?;
        if indicator.rain_centi_mm > MAX_RAIN_CENTI_MM
            || indicator.dry_days > period_days
            || indicator.policy_version == 0
            || indicator.evidence_ref.to_array() == [0; 32]
        {
            return Err(Error::InvalidIndicator);
        }

        let storage = env.storage().persistent();
        let storage_key = DataKey::Indicator(key.clone());
        if storage.has(&storage_key) {
            return Err(Error::IndicatorExists);
        }
        storage.set(&storage_key, &indicator);
        IndicatorRecorded {
            region_id: key.region_id,
            period: key.period,
            indicator,
        }
        .publish(&env);
        Ok(())
    }

    pub fn get_indicator(env: Env, key: IndicatorKey) -> Option<Indicator> {
        env.storage().persistent().get(&DataKey::Indicator(key))
    }

    pub fn record_benefit(
        env: Env,
        key: BenefitKey,
        region_id: u32,
        amount: i128,
    ) -> Result<(), Error> {
        Self::get_operators(env.clone())?.benefits.require_auth();
        if key.beneficiary_id.to_array() == [0; 32] {
            return Err(Error::InvalidBeneficiary);
        }
        validate_region(region_id)?;
        validate_period(&env, &key.period)?;
        if !(1..=MAX_BENEFIT_UNITS).contains(&amount) {
            return Err(Error::InvalidAmount);
        }

        let storage = env.storage().persistent();
        let storage_key = DataKey::Benefit(key.clone());
        if storage.has(&storage_key) {
            return Err(Error::BenefitExists);
        }
        let indicator_key = DataKey::Indicator(IndicatorKey {
            region_id,
            period: key.period.clone(),
        });
        let indicator: Indicator = storage.get(&indicator_key).ok_or(Error::IndicatorMissing)?;
        let benefit = Benefit {
            region_id,
            amount,
            policy_version: indicator.policy_version,
        };
        storage.set(&storage_key, &benefit);
        BenefitRecorded {
            region_id,
            key,
            benefit,
        }
        .publish(&env);
        Ok(())
    }

    pub fn get_benefit(env: Env, key: BenefitKey) -> Option<Benefit> {
        env.storage().persistent().get(&DataKey::Benefit(key))
    }

    pub fn upgrade(env: Env, new_wasm_hash: BytesN<32>) -> Result<(), Error> {
        Self::get_admin(env.clone())?.require_auth();
        if new_wasm_hash.to_array() == [0; 32] {
            return Err(Error::InvalidWasmHash);
        }
        env.deployer()
            .update_current_contract_wasm(new_wasm_hash.clone());
        UpgradeAuthorized { new_wasm_hash }.publish(&env);
        Ok(())
    }
}

fn validate_operators(admin: &Address, operators: &Operators) -> Result<(), Error> {
    if &operators.climate == admin
        || &operators.benefits == admin
        || operators.climate == operators.benefits
    {
        return Err(Error::InvalidOperators);
    }
    Ok(())
}

fn store_operators(env: &Env, operators: Operators) {
    env.storage()
        .instance()
        .set(&DataKey::Operators, &operators);
    OperatorsSet { operators }.publish(env);
}

fn validate_region(region_id: u32) -> Result<(), Error> {
    if region_id == 0 {
        return Err(Error::InvalidRegion);
    }
    Ok(())
}

fn validate_period(env: &Env, period: &Period) -> Result<u32, Error> {
    let days = period
        .end_day
        .checked_sub(period.start_day)
        .ok_or(Error::InvalidPeriod)?;
    let current_day = env.ledger().timestamp() / SECONDS_PER_DAY;
    if !(1..=MAX_PERIOD_DAYS).contains(&days) || u64::from(period.end_day) > current_day {
        return Err(Error::InvalidPeriod);
    }
    Ok(days)
}

#[cfg(test)]
mod test;

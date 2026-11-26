import re

from .contracts import ControlAction, Intent


_GENERAL_CONVERSATION_REQUESTS = frozenset(
	{
		"hello",
		"hi",
		"hey",
		"good morning",
		"good afternoon",
		"good evening",
		"how are you",
		"how's it going",
		"what's up",
		"thanks",
		"thank you",
		"thanks a lot",
		"thank you very much",
		"goodbye",
		"bye",
		"see you",
		"good night",
		"help",
		"what can you do",
		"what can you do for me",
		"what can i ask",
		"what can i ask you",
		"hei",
		"moi",
		"terve",
		"hyvää huomenta",
		"hyvää päivää",
		"hyvää iltaa",
		"mitä kuuluu",
		"kuinka voit",
		"kiitos",
		"kiitoksia",
		"kiitos paljon",
		"näkemiin",
		"hei hei",
		"moi moi",
		"mitä osaat",
		"mitä voin kysyä",
	}
)

_CONTROL_COMMANDS: dict[str, ControlAction] = {
	"turn on the light bar": "light_bar_on",
	"turn the light bar on": "light_bar_on",
	"light bar on": "light_bar_on",
	"enable the light bar": "light_bar_on",
	"sytytä valopalkki": "light_bar_on",
	"valopalkki päälle": "light_bar_on",
	"kytke valopalkki päälle": "light_bar_on",
	"turn off the light bar": "light_bar_off",
	"turn the light bar off": "light_bar_off",
	"light bar off": "light_bar_off",
	"disable the light bar": "light_bar_off",
	"sammuta valopalkki": "light_bar_off",
	"valopalkki pois": "light_bar_off",
	"kytke valopalkki pois": "light_bar_off",
	"turn on the work lights": "work_lights_on",
	"turn the work lights on": "work_lights_on",
	"work lights on": "work_lights_on",
	"enable the work lights": "work_lights_on",
	"sytytä työvalot": "work_lights_on",
	"työvalot päälle": "work_lights_on",
	"kytke työvalot päälle": "work_lights_on",
	"turn off the work lights": "work_lights_off",
	"turn the work lights off": "work_lights_off",
	"work lights off": "work_lights_off",
	"disable the work lights": "work_lights_off",
	"sammuta työvalot": "work_lights_off",
	"työvalot pois": "work_lights_off",
	"kytke työvalot pois": "work_lights_off",
	"enable trailer mode": "trailer_mode_on",
	"turn on trailer mode": "trailer_mode_on",
	"trailer mode on": "trailer_mode_on",
	"ota perävaunutila käyttöön": "trailer_mode_on",
	"perävaunutila päälle": "trailer_mode_on",
	"kytke perävaunutila päälle": "trailer_mode_on",
	"disable trailer mode": "trailer_mode_off",
	"turn off trailer mode": "trailer_mode_off",
	"trailer mode off": "trailer_mode_off",
	"poista perävaunutila käytöstä": "trailer_mode_off",
	"perävaunutila pois": "trailer_mode_off",
	"kytke perävaunutila pois": "trailer_mode_off",
	"enable night operations": "night_ops_on",
	"enable night ops": "night_ops_on",
	"night ops on": "night_ops_on",
	"ota yötoiminnot käyttöön": "night_ops_on",
	"yötoiminnot päälle": "night_ops_on",
	"disable night operations": "night_ops_off",
	"disable night ops": "night_ops_off",
	"night ops off": "night_ops_off",
	"poista yötoiminnot käytöstä": "night_ops_off",
	"yötoiminnot pois": "night_ops_off",
	"cycle cabin lights": "cycle_cabin_lights",
	"change cabin light color": "cycle_cabin_lights",
	"vaihda ohjaamon valojen väriä": "cycle_cabin_lights",
	"kierrätä ohjaamon valoja": "cycle_cabin_lights",
}

_UNCLASSIFIED_REQUEST_REASON = (
	"I cannot safely classify that request. Please ask a supported vehicle-data question "
	"or use a supported general-conversation request."
)


class KeywordIntentInterpreter:
	"""Route supported vehicle questions and an exact allowlist of general conversation."""

	_DIAGNOSTIC_TERMS = (
		"recent diagnostics",
		"diagnostic history",
		"fault code",
		"check engine",
		"vikakoodi",
		"diagnostiikka",
	)

	_SENSOR_PHRASES = (
		("engine_temperature_c", ("engine temperature", "engine temp", "moottorin lämpötila")),
		("coolant_temperature_c", ("coolant temperature", "coolant temp", "jäähdytysnesteen lämpötila")),
		("oil_temperature_c", ("oil temperature", "oil temp", "öljyn lämpötila")),
		("battery_voltage_v", ("battery voltage", "akkujännite")),
		("rpm", ("rpm", "engine speed", "moottorin kierrosluku")),
		("speed_kmh", ("vehicle speed", "car speed", "gps speed", "ajonopeus")),
		("engine_state", ("engine state", "is the engine running", "moottori käynnissä")),
	)

	_VEHICLE_TERMS = (
		"car", "vehicle", "engine", "motor", "coolant", "temperature", "rpm", "speed",
		"battery", "sensor", "oil", "maintenance", "service", "mileage", "diagnostic",
		"drive", "driving", "reading", "measurement", "miles", "kilometers", "odometer",
		"brake", "tire", "tyre", "repair", "mechanic", "alternator", "voltage",
		"transmission", "gearbox", "clutch", "fuel", "pressure", "overheating",
		"overheat", "starter", "spark plug", "injector", "exhaust", "ecu", "obd",
		"cooling system", "cabin", "dashboard", "light", "lights", "lighting",
		"trailer", "night ops", "night operations", "autoni", "ajoneuvo", "auto",
		"moottori", "jäähdytys", "lämpötila", "öljy", "huolto", "mittari",
		"akku", "nopeus", "vikakoodi", "valo", "valot", "valopalkki",
		"työvalot", "perävaunu", "yötoiminnot", "ohjaamon",
	)

	_PERSONAL_OR_CURRENT_TERMS = (
		"my ", "our ", "your ", "mine", "current", "currently", "right now", "today",
		"i ", "it ", "it's", "its ", "this ", "that ",
		"autoni", "ajoneuvoni", "minun", "nyt",
	)

	def interpret(self, user_text: str) -> Intent:
		normalized = _normalize_request(user_text)

		control_action = resolve_control_action(normalized)
		if control_action is not None:
			return Intent("control", control_action=control_action)

		maintenance_subject = any(
			term in normalized
			for term in ("maintenance", "service", "oil", "öljy", "huolto", "brake", "tire", "tyre", "repair")
		)
		if maintenance_subject and any(
			term in normalized for term in ("should", "due", "next", "interval", "suosit", "milloin kannattaa")
		):
			return Intent(
				"unverified",
				reason="I cannot verify a vehicle-specific maintenance recommendation from the available records.",
			)
		maintenance_record_query = maintenance_subject and any(
			term in normalized
			for term in (
				"history", "records", "recorded", "last", "when", "changed",
				"change", "replace", "replaced", "performed", "viime", "vaih",
			)
		)
		if maintenance_record_query:
			if any(term in normalized for term in ("history", "records", "historia", "huollot")):
				return Intent("tool", "get_maintenance_history", {})
			filter_text = next(
				(
					name
					for name, terms in (
						("oil", ("oil", "öljy")),
						("brake", ("brake",)),
						("tire", ("tire", "tyre")),
					)
					if any(term in normalized for term in terms)
				),
				None,
			)
			return Intent(
				"tool",
				"get_maintenance_history" if filter_text else "get_last_maintenance_record",
				{},
				maintenance_filter=filter_text,
			)

		if any(term in normalized for term in self._DIAGNOSTIC_TERMS):
			return Intent("tool", "get_recent_diagnostics", {})

		for field, phrases in self._SENSOR_PHRASES:
			if any(phrase in normalized for phrase in phrases):
				return Intent("tool", "get_current_telemetry", {}, requested_field=field)

		if any(term in normalized for term in (
			"current telemetry",
			"current readings",
			"my readings",
			"my measurements",
			"vehicle status",
			"car status",
			"mittarit",
			"ajoneuvon tila",
		)):
			return Intent("tool", "get_current_telemetry", {})

		if is_allowlisted_general_conversation(normalized):
			return Intent("chat")

		if is_vehicle_specific_request(normalized):
			return Intent(
				"unverified",
				reason="I cannot verify that vehicle-specific question with the available read-only data.",
			)
		return Intent("unverified", reason=_UNCLASSIFIED_REQUEST_REASON)


def is_allowlisted_general_conversation(user_text: str) -> bool:
	"""Return whether text exactly matches a supported, non-technical chat request."""
	return _normalize_request(user_text) in _GENERAL_CONVERSATION_REQUESTS


def resolve_control_action(user_text: str) -> ControlAction | None:
	"""Resolve an exact, explicitly allowlisted control request."""
	return _CONTROL_COMMANDS.get(_normalize_request(user_text))


def is_vehicle_specific_request(user_text: str) -> bool:
	normalized = _normalize_request(user_text)
	return any(
		term in normalized for term in KeywordIntentInterpreter._VEHICLE_TERMS
	) or any(
		term in normalized for term in KeywordIntentInterpreter._PERSONAL_OR_CURRENT_TERMS
	)


def _normalize_request(user_text: str) -> str:
	return re.sub(r"\s+", " ", user_text.casefold()).strip(" \t\r\n.!?,;:")

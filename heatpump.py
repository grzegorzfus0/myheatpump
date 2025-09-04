import datetime
import time
import appdaemon.plugins.hass.hassapi as hass
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC


class MyHeatpump(hass.Hass):

    def initialize(self):
        self.driver = self.setup_driver()
        self.login()
        self.listen_event(self.set_heating_temp, "heatpump_event", namespace="hass")

        self.run_every(self.fetch_real_time_data, datetime.datetime.now(), 120)
        self.run_every(self.fetch_settings_data, datetime.datetime.now(), 120)
        self.run_every(self.check_heatpump_status, datetime.datetime.now(), 500)

    def setup_driver(self):
        options = Options()
        options.add_argument('--headless')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-gpu')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--window-size=1920,1080')
        options.add_argument('--disable-extensions')
        prefs = {"profile.managed_default_content_settings.images": 2}
        options.add_experimental_option("prefs", prefs)
        return webdriver.Chrome(options=options)

    def login(self):
        try:
            self.driver.get('https://www.myheatpump.com/a/login')
            time.sleep(2)

            self.driver.find_element(By.ID, "username").send_keys("XXX")
            self.driver.find_element(By.ID, "password").send_keys("XXX")
            self.driver.find_element(By.ID, "btnSubmit").click()

            time.sleep(2)
            self.log("Successfully logged in to the heat pump portal.")
        except Exception as e:
            self.log(f"Login failed: {e}", level="ERROR")

    def inject_css(self):
        css = ".collapse { display: contents; }"
        script = """
        var style = document.createElement('style');
        style.type = 'text/css';
        style.innerHTML = arguments[0];
        document.head.appendChild(style);
        """
        self.driver.execute_script(script, css)
        self.log("Injected CSS override for .collapse.")

    def fetch_real_time_data(self, kwargs):
        try:
            working_mode_map = {
                "0": "Standby",
                "1": "Sanitary Hot Water",
                "2": "Heating",
                "3": "Cooling",
            }

            self.log("fetch_real_time_data")

            self.driver.get('https://www.myheatpump.com/a/amt/realdata/form?mn=2288&devid=1')
            time.sleep(2)

            self.set_state("sensor.outdoor_temperature", state=f"{self.driver.find_element(By.ID, 'par24').get_attribute('value')} °C", attributes={"friendly_name": "Outdoor Temperature", "device_class": "temperature"}, namespace="hass")
            self.set_state("sensor.sanitary_hot_water_temp", state=f"{self.driver.find_element(By.ID, 'par7').get_attribute('value')} °C", attributes={"friendly_name": "Sanitary Hot Water Temp", "device_class": "temperature"}, namespace="hass")
            self.set_state("sensor.water_temp_after_mixing_valve_1", state=f"{self.driver.find_element(By.ID, 'par9').get_attribute('value')} °C", attributes={"friendly_name": "Water Temp After Mixing Valve 1", "device_class": "temperature"}, namespace="hass")
            self.set_state("sensor.water_temp_after_mixing_valve_2", state=f"{self.driver.find_element(By.ID, 'par10').get_attribute('value')} °C", attributes={"friendly_name": "Water Temp After Mixing Valve 2", "device_class": "temperature"}, namespace="hass")
            self.set_state("sensor.current_unit_working_mode", state=working_mode_map.get(self.driver.find_element(By.ID, "par1").get_attribute("value"), "Unknown Mode"), attributes={"friendly_name": "Unit Working Mode"}, namespace="hass")
            self.set_state("sensor.unit_compressor_speed", state=self.driver.find_element(By.ID, 'par20').get_attribute('value'), attributes={"friendly_name": "Comp. Speed", "unit_of_measurement": "Hz"}, namespace="hass")
            self.set_state("sensor.pump1", state="on" if self.driver.find_element(By.ID, "par34").get_attribute("value") == "1" else "off", attributes={"friendly_name": "Pump statue P1"}, namespace="hass")
            self.set_state("sensor.pump2", state="on" if self.driver.find_element(By.ID, "par35").get_attribute("value") == "1" else "off", attributes={"friendly_name": "Pump statue P2"}, namespace="hass")
        except Exception as e:
            self.log(f"Error fetching real-time data: {e}", level="ERROR")

    def check_heatpump_status(self, kwargs):
        try:
            self.log("Checking heat pump status image...")

            # Open the device list page
            self.driver.get("https://www.myheatpump.com/a/amt/deviceList/index")
            time.sleep(3)

            # Switch to the first iframe (adjust index if necessary)
            iframe = self.driver.find_element(By.TAG_NAME, "iframe")
            self.driver.switch_to.frame(iframe)

            # Now search for images inside the iframe
            images = self.driver.find_elements(By.TAG_NAME, "img")
            for i, img in enumerate(images):
                self.log(f"Image {i}: {img.get_attribute('src')}")

            found = any("status1.jpg" in img.get_attribute("src") for img in images)

            if found:
                self.set_state(
                    "binary_sensor.heatpump_error",
                    state="off",
                    attributes={"friendly_name": "Heat Pump Error"},
                    namespace="hass"
                )
                self.log("Heat pump status OK (status1.jpg found).")
            else:
                self.set_state(
                    "binary_sensor.heatpump_error",
                    state="on",
                    attributes={"friendly_name": "Heat Pump Error"},
                    namespace="hass"
                )
                self.log("Heat pump ERROR: status1.jpg not found.", level="ERROR")
        except Exception as e:
            self.log(f"Error checking heat pump status: {e}", level="ERROR")
            # Fallback: set error state
            self.set_state(
                "binary_sensor.heatpump_error",
                state="on",
                attributes={"friendly_name": "Heat Pump Error"},
                namespace="hass"
            )

    def fetch_settings_data(self, kwargs):
        try:
            self.log("fetch_settings_data")

            self.driver.get('https://www.myheatpump.com/a/amt/setdata/form?mn=2288&devid=1')
            time.sleep(2)

            temp_heating_circuit_1 = self.driver.find_element(By.ID, "par38").get_attribute("value")
            temp_heating_circuit_2 = self.driver.find_element(By.ID, "par75").get_attribute("value")
            delta_stop = self.driver.find_element(By.ID, "par20").get_attribute("value")
            delta_restart = self.driver.find_element(By.ID, "par21").get_attribute("value")
            speed_reduction = self.driver.find_element(By.ID, "par22").get_attribute("value")

            self.set_state("sensor.set_temp_heating_circuit_1", state=temp_heating_circuit_1, attributes={"friendly_name": "Set Temp. Heating Circuit 1", "unit_of_measurement": "°C"}, namespace="hass")
            self.set_state("sensor.set_temp_heating_circuit_2", state=temp_heating_circuit_2, attributes={"friendly_name": "Set Temp. Heating Circuit 2", "unit_of_measurement": "°C"}, namespace="hass")
            self.set_state("sensor.heating_stops_on_delta", state=delta_stop, attributes={"friendly_name": "Stops Based on Water ∆T"}, namespace="hass")
            self.set_state("sensor.heating_restarts_on_delta", state=delta_restart, attributes={"friendly_name": "Restarts Based on Water ∆T"}, namespace="hass")
            self.set_state("sensor.compressor_speed_reduction_on_delta", state=speed_reduction, attributes={"friendly_name": "∆T Compressor Speed-reduction"}, namespace="hass")

            self.call_service("input_number/set_value", entity_id="input_number.heating_temperature_mixing_valve_1", value=float(temp_heating_circuit_1), namespace="hass")
            self.call_service("input_number/set_value", entity_id="input_number.heating_temperature_mixing_valve_2", value=float(temp_heating_circuit_2), namespace="hass")
            self.call_service("input_number/set_value", entity_id="input_number.heating_temperature_delta_stop", value=float(delta_stop), namespace="hass")
            self.call_service("input_number/set_value", entity_id="input_number.heating_temperature_delta_restart", value=float(delta_restart), namespace="hass")
            self.call_service("input_number/set_value", entity_id="input_number.heating_temperature_compressor_speed_reduction", value=float(speed_reduction), namespace="hass")

            select = Select(self.driver.find_element(By.ID, "par4"))
            selected_text = select.first_selected_option.text
            self.call_service("input_select/select_option", entity_id="input_select.heat_pump_mode", option=selected_text, namespace="hass")

            select_unit_mode = Select(self.driver.find_element(By.ID, "par1"))
            select_unit_mode_text = select_unit_mode.first_selected_option.text
            self.call_service("input_select/select_option", entity_id="input_select.heat_pump_unit_mode", option=select_unit_mode_text, namespace="hass")

        except Exception as e:
            self.log(f"Error fetching settings data: {e}", level="ERROR")

    def set_heating_temp(self, event_name, data, kwargs):
        input_to_parvalue_map = {
            "circuit_1": "par38",
            "circuit_2": "par75",
            "delta_stop": "par20",
            "delta_restart": "par21",
            "speed_reduction": "par22",
            "pump_mode": "par4",
            "unit_mode": "par1"
        }

        working_mode_map = {
            "Standby": "0",
            "Heating": "1",
            "Cooling": "2",
            "Sanitary Hot Water": "3",
            "Auto": "4"
        }

        unit_mode_map = {
            "OFF": "0",
            "ON": "1"
        }

        circuit = str(data.get("circuit", ""))
        temp_value = data.get("value")
        field_id = input_to_parvalue_map.get(circuit, None)

        self.log(f"Received event: {event_name} | Circuit: {circuit} | Temp: {temp_value} | Field ID: {field_id}")

        if not field_id:
            self.log(f"Invalid circuit specified: {circuit}", level="ERROR")
            return

        try:
            self.driver.get('https://www.myheatpump.com/a/amt/setdata/form?mn=2288&devid=1')
            self.inject_css()
            wait = WebDriverWait(self.driver, 10)
            wait.until(EC.presence_of_element_located((By.ID, field_id)))

            if circuit == 'pump_mode':
                value_to_send = working_mode_map.get(temp_value)
                select_element = Select(self.driver.find_element(By.ID, field_id))
                select_element.select_by_value(value_to_send)
            elif circuit == 'unit_mode':
                value_to_send = unit_mode_map.get(temp_value)
                select_element = Select(self.driver.find_element(By.ID, field_id))
                select_element.select_by_value(value_to_send)
            else:
                input_field = self.driver.find_element(By.ID, field_id)
                input_field.clear()
                input_field.send_keys(str(temp_value))

            self.driver.execute_script("doSave(arguments[0]);", field_id)
            self.log(f"Temperature for {circuit.replace('_', ' ').capitalize()} updated to {temp_value} °C")
            self.fetch_settings_data(None)

        except Exception as e:
            self.log(f"Error setting temperature for {circuit}: {e}", level="ERROR")

    def terminate(self):
        if self.driver:
            self.driver.quit()
            self.log("WebDriver session closed.")

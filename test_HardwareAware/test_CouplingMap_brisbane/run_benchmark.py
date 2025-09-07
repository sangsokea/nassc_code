#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# (C) Copyright Ji Liu and Luciano Bello 2020.
#
# This code is licensed under the Apache License, Version 2.0. You may
# obtain a copy of this license in the LICENSE.txt file in the root directory
# of this source tree or at http://www.apache.org/licenses/LICENSE-2.0.
#
# Any modifications or derivative works of this code must retain this
# copyright notice, and modified files need to carry a notice indicating
# that they have been altered from the originals.

# the original file is from https://github.com/1ucian0/rpo.git and has been modified by Peiyi Li

import argparse
import csv
import yaml
from importlib import import_module
from os import path

from benchmark import Result
from qiskit.transpiler import CouplingMap
from qiskit.providers.aer.noise import NoiseModel
from hamap import IBMQHardwareArchitecture
from hamap.hardware.IBMQHardwareArchitecture import cnot_execution_time_function

import warnings
warnings.filterwarnings('ignore')

class MyHardwareArchitecture(IBMQHardwareArchitecture):
    @staticmethod
    def _get_link_properties_dict_for_brisbane(backend_properties, source: int, sink: int):
        for gate in backend_properties.gates:
            if gate.gate not in ["ecr", "cx"]:
                continue
            if len(gate.qubits) != 2:
                continue
            
            if (gate.qubits[0] == source and gate.qubits[1] == sink) or \
               (gate.qubits[0] == sink and gate.qubits[1] == source):
                properties = {
                    param.name: IBMQHardwareArchitecture._get_value(
                        param.value, param.unit
                    )
                    for param in gate.parameters
                }
                return properties
        return None

    def __init__(self, backend, weight_func=None, incoming_graph_data=None, **kwargs):
        super(IBMQHardwareArchitecture, self).__init__(incoming_graph_data, **kwargs)
        self._ignored_gates = {"barrier"}
        if weight_func is None:
            weight_func = cnot_execution_time_function

        self._weight_func = weight_func

        backend_configuration = backend.configuration()
        qubit_number = backend_configuration.n_qubits
        coupling_map = backend_configuration.coupling_map
        self.backend_configuration=backend_configuration
        backend_properties = backend.properties()
        qubit_properties = backend_properties.qubits
        gate_properties = backend_properties.gates
        qubit_indices = list()
        for qubit_index in range(qubit_number):
            added_qubit_index = self.add_qubit(
                **IBMQHardwareArchitecture._get_qubit_properties_dict(
                    qubit_index, qubit_properties, gate_properties
                )
            )
            qubit_indices.append(added_qubit_index)

        edges = set()
        for u, v in coupling_map:
            edges.add(tuple(sorted((u, v))))
        
        for source, sink in edges:
            link_properties = MyHardwareArchitecture._get_link_properties_dict_for_brisbane(
                backend_properties, source, sink
            )
            if link_properties is None:
                print(f"Warning: No properties found for link ({source}, {sink})")
                link_properties = {}
            
            self.add_link(source, sink, **link_properties)
            self.add_link(sink, source, **link_properties)

        self.update_link_weights()

parser = argparse.ArgumentParser(description='Runs a benchmark.')
parser.add_argument('yamlfile', metavar='file.yaml', nargs=1, help='YAML configuration file')
args = parser.parse_args()
yamlfile = args.yamlfile[0]

with open(yamlfile) as file:
    configuration = yaml.load(file, Loader=yaml.FullLoader)

suite = import_module(configuration['suite'])
passmanagers = []
for pm_line in configuration['pass managers']:
    pm_module, pm_func = pm_line.split(':')
    passmanagers.append(getattr(import_module(pm_module), pm_func))

be_module, be_func = configuration.get('backend').split(':')
backend_instance = getattr(import_module(be_module), be_func)()
noise_model = NoiseModel.from_backend(backend_instance)
coupling_map = CouplingMap(backend_instance.configuration().coupling_map)
basis_gates = noise_model.basis_gates
shots = configuration.get('shots', 1024)
hardware_arch = MyHardwareArchitecture(backend_instance)


fields = configuration['fields']
times = configuration.get('times', 1)
resultfile = path.join('results', '%s.csv' % path.basename(yamlfile).split('.')[0])

print('suite:', configuration['suite'])
print('times:', str(times))
print('result file:', resultfile)

with open(resultfile, 'w') as csvfile:
    writer = csv.DictWriter(csvfile, fieldnames=fields)
    writer.writeheader()

    circuit = suite.circuits()
    result = Result(circuit, basis_gates=basis_gates, coupling_map=coupling_map, routing_method="sabre", shots=shots, noise_model=noise_model, backend=backend_instance)
    result.run_pms(passmanagers, times=times)
    writer.writerow(result.row(fields))

    result = Result(circuit, basis_gates=basis_gates, coupling_map=coupling_map, routing_method="NASSCSwap", shots=shots, noise_model=noise_model, backend=backend_instance)
    result.run_pms(passmanagers, times=times)
    writer.writerow(result.row(fields))

    result = Result(circuit, basis_gates=basis_gates, coupling_map=coupling_map, routing_method="sabre_noise", shots=shots, noise_model=noise_model, hardware=hardware_arch, backend=backend_instance)
    result.run_pms(passmanagers, times=times)
    writer.writerow(result.row(fields))

    result = Result(circuit, basis_gates=basis_gates, coupling_map=coupling_map, routing_method="NASSCSwapConsiderNoise", shots=shots, noise_model=noise_model, hardware=hardware_arch, backend=backend_instance)
    result.run_pms(passmanagers, times=times)
    writer.writerow(result.row(fields))
variable "environment" {
  type = string
}

variable "project_name" {
  type = string
}

variable "global_cluster_id" {
  type = string
}

variable "engine_version" {
  type = string
}

variable "primary_instance_class" {
  type = string
}

variable "primary_instance_count" {
  type = number
}

variable "replica_instance_count" {
  type = number
}

variable "database_name" {
  type = string
}

variable "master_username" {
  type      = string
  sensitive = true
}

variable "master_password" {
  type      = string
  sensitive = true
}

variable "primary_subnet_ids" {
  type = list(string)
}

variable "secondary_subnet_ids" {
  type = list(string)
}

variable "tertiary_subnet_ids" {
  type = list(string)
}

variable "primary_vpc_id" {
  type = string
}

variable "secondary_vpc_id" {
  type = string
}

variable "tertiary_vpc_id" {
  type = string
}

variable "primary_vpc_cidr" {
  type = string
}

variable "secondary_vpc_cidr" {
  type = string
}

variable "tertiary_vpc_cidr" {
  type = string
}
